"""
Views for product management (CRUD operations).
"""

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, Q
from django.http import (
    Http404,
    HttpResponseBadRequest,
    JsonResponse,
)
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods

from sellers.models import ANONYMOUS_SELLER_NAME, Seller

from .categories import picker_data
from .forms import MAX_IMAGE_MB, MAX_PHOTOS, ProductForm
from .models import PhotoUpload, Product, ProductImage
from .photos import (
    add_photo,
    add_posted_files,
    missing_message,
    pending_uploads,
    photo_item,
    posted_ids,
)
from .popularity import recent_viewer_count, record_view
from .quality import COUNT_TIPS, TEXT_RULES, TEXT_TIPS, listing_report

# Statuses a seller can move to published / archived from the edit form
PUBLISHABLE_STATUSES = ("draft", "expired", "archived")
ARCHIVABLE_STATUSES = ("draft", "published", "expired")


def publish_error(seller, product):
    """Why the product can't be published right now, or None if it can."""
    if not product.images.exists():
        return "Dodajte bar jednu fotografiju pre objavljivanja."
    if not seller.can_publish(product):
        return seller.listing_limit_message()
    return None


def publish_listing(seller, product):
    """
    Publish product if publish_error allows it; returns the error or None.

    The seller row is locked while checking and publishing, so two publishes
    at once (two tabs, a double click) can't both take the last free slot.
    """
    with transaction.atomic():
        Seller.objects.select_for_update().filter(pk=seller.pk).first()
        error = publish_error(seller, product)
        if error is None:
            product.publish()
    return error


def _get_seller_or_403(request):
    """The signed-in user's shop, or None if they have not opened one."""
    if not request.user.is_authenticated or not request.user.is_seller:
        return None
    return request.user.seller_profile


def _seller_for(request):
    """The signed-in user's seller profile, opened quietly when they first
    save a listing or upload a photo for one (never just by looking).

    Free (Garazna) sellers have no store to set up; a store comes with the
    paid tiers (Seller.has_store). Seller.open_for is idempotent.
    """
    return _get_seller_or_403(request) or Seller.open_for(request.user)


def _last_used_defaults(seller):
    """Category and condition of the seller's latest listing, as form initial."""
    last = (
        seller.products.filter(is_deleted=False)
        .order_by("-created_at")
        .values("category", "condition")
        .first()
    )
    return {k: v for k, v in (last or {}).items() if v is not None}


def _photos_url(product):
    return reverse("product_edit", args=[product.id]) + "#fotografije"


def _form_context(seller, form, photos, photo_errors, product=None, user=None):
    """What product_form.html needs, for a new or an existing listing.

    ``seller`` is None on a first listing until it is saved; the form then
    shows what the new seller will look like (an unsaved Seller of ``user``).
    """
    new_seller = seller is None
    if new_seller:
        seller = Seller(user=user)
    context = {
        "form": form,
        "product": product,
        "photos": [photo_item(photo) for photo in photos],
        "photo_errors": photo_errors,
        "max_photos": MAX_PHOTOS,
        "max_image_mb": MAX_IMAGE_MB,
        "shop_name": seller.display_name,
        "shop_name_is_generic": seller.display_name == ANONYMOUS_SELLER_NAME,
        # For the live tips in the preview (static/js/listing-preview.js)
        "text_tips": TEXT_TIPS,
        "tip_rules": TEXT_RULES,
        "count_tips": COUNT_TIPS,
        # For the category picker (static/js/category-picker.js)
        "category_picker": picker_data(form.category_tree, form.category_ids, seller),
    }
    if product is None:
        context.update(
            page_title="Dodaj proizvod",
            # By user: the seller may be opened while the form is open
            autosave_key=f"product-form:u{seller.user_id}:new",
            listings_left=(
                seller.monthly_listing_limit
                if new_seller
                else seller.listings_left_this_month()
            ),
            listing_limit_message=seller.listing_limit_message(),
            # Paid tiers list in batches: publish and open a blank form (#95)
            can_add_next=seller.has_store,
        )
    else:
        context.update(
            page_title=f"Izmeni: {product.title}",
            autosave_key=f"product-form:{seller.id}:{product.id}",
            can_publish_action=product.status in PUBLISHABLE_STATUSES,
            can_archive_action=product.status in ARCHIVABLE_STATUSES,
        )
    return context


@login_required
@require_http_methods(["GET", "POST"])
def product_create_view(request):
    """
    Create a new product: photos first, then the details, on one page.

    Photos arrive as PhotoUploads (one request each, see products.photos)
    and are attached in the posted order when the listing is saved.
    """
    uploads, photo_errors = [], []
    if request.method == "POST":
        seller = _seller_for(request)
        form = ProductForm(request.POST)
        ids = posted_ids(request.POST.getlist("photos"))
        uploads = pending_uploads(seller, ids)
        # Purged after 24h, or discarded in another tab
        missing = len(ids) - len(uploads)
        added, photo_errors = add_posted_files(request, seller)
        uploads += added
        if form.is_valid():
            with transaction.atomic():
                product = form.save(commit=False)
                product.seller = seller
                product.status = "draft"
                product.save()
                # Lock and read again: a second submit of the same form or
                # the nightly purge may have taken some of them meanwhile
                wanted = [upload.id for upload in uploads]
                locked = pending_uploads(seller, wanted, lock=True)
                missing += len(wanted) - len(locked)
                kept, extra = locked[:MAX_PHOTOS], locked[MAX_PHOTOS:]
                for order, upload in enumerate(kept):
                    upload.attach_to(product, order)
                for upload in extra:
                    upload.delete()  # its files go with it (products.signals)

            warned = bool(missing or photo_errors or extra)
            if missing:
                messages.warning(request, missing_message(missing))
            for error in photo_errors:
                messages.warning(request, error)
            if extra:
                messages.warning(
                    request, f"Sačuvano je prvih {MAX_PHOTOS} fotografija."
                )
            action = request.POST.get("action")
            if action in ("publish", "publish_next"):
                # Same rules as everywhere: a photo, and a free listing slot
                error = publish_listing(seller, product)
                if error:
                    # Fix this one first, whichever button was pressed
                    messages.error(request, f"Nacrt je sačuvan, ali: {error}")
                    if not kept:
                        return redirect(_photos_url(product))
                elif action == "publish_next" and seller.has_store and not warned:
                    # Straight to a blank form; category and condition carry
                    # over through _last_used_defaults (#95). Photo warnings
                    # belong next to this listing, so those go there instead.
                    messages.success(
                        request,
                        f'"{product.title}" je objavljen. Dodajte sledeći oglas.',
                    )
                    return redirect("product_create")
                else:
                    messages.success(
                        request, f'"{product.title}" je objavljen i vidljiv kupcima.'
                    )
            elif kept:
                messages.success(request, "Nacrt je sačuvan.")
            else:
                messages.success(
                    request,
                    "Nacrt je sačuvan. Dodajte fotografije da biste ga objavili.",
                )
            return redirect("product_seller_detail", product_id=product.id)
        if missing:
            photo_errors.insert(0, missing_message(missing))
    else:
        seller = _get_seller_or_403(request)
        initial = _last_used_defaults(seller) if seller else {}
        form = ProductForm(initial=initial)
        if form.initial.get("category") not in form.category_ids:
            form.initial.pop("category", None)  # no longer offered to sellers

    return render(
        request,
        "products/product_form.html",
        _form_context(seller, form, uploads, photo_errors, user=request.user),
    )


@login_required
@require_http_methods(["GET", "POST"])
def product_edit_view(request, product_id):
    """
    Edit an existing product. Photos are added, removed and reordered on
    the spot (AJAX), so only the details are saved with the form.
    """
    seller = _get_seller_or_403(request)
    if not seller:
        raise PermissionDenied

    product = get_object_or_404(Product, id=product_id, seller=seller)

    photo_errors = []
    if request.method == "POST":
        form = ProductForm(request.POST, instance=product)
        _, photo_errors = add_posted_files(request, seller, product)
        if form.is_valid():
            product = form.save()
            for error in photo_errors:
                messages.warning(request, error)
            action = request.POST.get("action")

            if action == "publish" and product.status in PUBLISHABLE_STATUSES:
                error = publish_listing(seller, product)
                if error:
                    messages.error(request, f"Izmene su sačuvane, ali: {error}")
                    if not product.images.exists():
                        return redirect(_photos_url(product))
                    return redirect("product_seller_detail", product_id=product.id)
                messages.success(request, f'"{product.title}" je objavljen.')
            elif action == "archive" and product.status in ARCHIVABLE_STATUSES:
                product.status = "archived"
                product.save()
                messages.success(request, f'"{product.title}" je arhiviran.')
            else:
                messages.success(request, "Proizvod je uspešno ažuriran.")
            return redirect("product_seller_detail", product_id=product.id)
    else:
        form = ProductForm(instance=product)

    return render(
        request,
        "products/product_form.html",
        _form_context(seller, form, product.images.all(), photo_errors, product),
    )


@login_required
@require_http_methods(["GET", "POST"])
def product_delete_view(request, product_id):
    """
    Delete a product (soft delete).
    """
    seller = _get_seller_or_403(request)
    if not seller:
        raise PermissionDenied

    product = get_object_or_404(Product, id=product_id, seller=seller)

    if request.method == "POST":
        # Soft delete: keeps sales and chats linked and the listing slot used
        product.soft_delete()
        messages.success(request, f'Proizvod "{product.title}" je obrisan.')
        return redirect("seller_products_list")

    context = {
        "product": product,
    }

    return render(request, "products/product_confirm_delete.html", context)


@login_required
@require_http_methods(["GET"])
def product_detail_view(request, product_id):
    """
    View product details (seller view with edit option).
    """
    seller = _get_seller_or_403(request)
    if not seller:
        raise Http404("No shop")

    product = get_object_or_404(Product, id=product_id, seller=seller)
    images = list(product.images.all())

    context = {
        "product": product,
        "images": images,
        "report": listing_report(product, images),
        "is_owner": product.seller == seller,
        "publish_error": publish_error(seller, product),
        "uses_listing_slot": product.needs_new_listing_period,
        "listings_left": seller.listings_left_this_month(),
    }

    return render(request, "products/product_detail.html", context)


@login_required
@require_http_methods(["GET"])
def product_images_view(request, product_id):
    """Old photo page: photos are now managed on the listing form."""
    seller = _get_seller_or_403(request)
    if not seller:
        raise PermissionDenied
    product = get_object_or_404(Product, id=product_id, seller=seller)
    return redirect(_photos_url(product))


@login_required
@require_http_methods(["POST"])
def photo_upload_view(request):
    """
    Upload one photo from the listing form (AJAX).

    With a product id the photo is added to that listing; without one it
    is kept as a pending upload until the new listing is saved.
    """
    file = request.FILES.get("photo")
    if file is None:
        return JsonResponse({"error": "Izaberite fotografiju."}, status=400)

    product = None
    if "product" in request.POST:
        seller = _get_seller_or_403(request)
        if not seller:
            return JsonResponse({"error": "Morate biti prodavac."}, status=403)
        product_id = request.POST["product"]
        if not product_id.isdigit():
            raise Http404("No such product.")
        product = get_object_or_404(Product, id=int(product_id), seller=seller)
    else:
        # A photo for a first listing opens the seller
        seller = _seller_for(request)

    try:
        photo = add_photo(seller, file, product)
    except ValidationError as error:
        return JsonResponse({"error": " ".join(error.messages)}, status=400)
    return JsonResponse(photo_item(photo).as_json(), status=201)


@login_required
@require_http_methods(["POST"])
def photo_upload_discard_view(request, upload_id):
    """Remove a pending upload from a listing form that isn't saved yet."""
    seller = _get_seller_or_403(request)
    if not seller:
        return JsonResponse({"error": "Morate biti prodavac."}, status=403)
    upload = get_object_or_404(PhotoUpload, id=upload_id, seller=seller)
    upload.delete()  # its files go with it (products.signals)
    return JsonResponse({"status": "success"})


@login_required
@require_http_methods(["POST"])
def product_image_delete_view(request, image_id):
    """
    Delete a specific product image.
    """
    seller = _get_seller_or_403(request)
    if not seller:
        raise PermissionDenied

    image = get_object_or_404(
        ProductImage, id=image_id, product__seller=seller, product__is_deleted=False
    )
    product = image.product

    image.delete()

    if request.headers.get("X-Requested-With") == "XMLHttpRequest":
        return JsonResponse(
            {"status": "success", "message": "Image deleted successfully."}
        )

    messages.success(request, "Fotografija je obrisana.")
    return redirect(_photos_url(product))


@login_required
@require_http_methods(["POST"])
def product_image_move_view(request, image_id):
    """
    Move a photo to the front (cover), or one place up or down.

    Plain POST so it works without JavaScript; orders are renumbered 0..n-1.
    """
    seller = _get_seller_or_403(request)
    if not seller:
        raise PermissionDenied

    image = get_object_or_404(
        ProductImage, id=image_id, product__seller=seller, product__is_deleted=False
    )
    product = image.product
    direction = request.POST.get("to")

    with transaction.atomic():
        images = list(product.images.select_for_update())
        index = images.index(image)
        if direction == "first":
            new_index = 0
        elif direction == "up":
            new_index = max(index - 1, 0)
        elif direction == "down":
            new_index = min(index + 1, len(images) - 1)
        else:
            return HttpResponseBadRequest("Unknown direction.")

        images.insert(new_index, images.pop(index))
        for order, item in enumerate(images):
            if item.order != order:
                item.order = order
                item.save(update_fields=["order"])

    if direction == "first" and index != 0:
        messages.success(request, "Naslovna fotografija je promenjena.")
    url = reverse("product_edit", args=[product.id])
    return redirect(f"{url}#image-{image.id}")


@login_required
@require_http_methods(["POST"])
def product_image_reorder_view(request, product_id):
    """
    Reorder product images (AJAX).
    """
    seller = _get_seller_or_403(request)
    if not seller:
        return JsonResponse({"status": "error", "message": "Unauthorized"}, status=403)

    product = get_object_or_404(Product, id=product_id, seller=seller)

    # Expect JSON data with image order
    import json

    try:
        data = json.loads(request.body)
        image_ids = data.get("image_ids", [])

        with transaction.atomic():
            # Reorders of one listing take turns; the browser sends them one
            # at a time too, so the last order the seller made wins
            Product.objects.select_for_update().filter(pk=product.pk).first()
            for order, image_id in enumerate(image_ids):
                ProductImage.objects.filter(id=image_id, product=product).update(
                    order=order
                )

        return JsonResponse(
            {"status": "success", "message": "Images reordered successfully."}
        )
    except (json.JSONDecodeError, ValueError) as e:
        return JsonResponse({"status": "error", "message": str(e)}, status=400)


@login_required
@require_http_methods(["POST"])
def product_publish_view(request, product_id):
    """
    Publish a product (draft to published).
    """
    seller = _get_seller_or_403(request)
    if not seller:
        raise PermissionDenied

    product = get_object_or_404(Product, id=product_id, seller=seller)

    error = publish_listing(seller, product)
    if error:
        messages.error(request, error)
        if not product.images.exists():
            return redirect(_photos_url(product))
        return redirect("seller_products_list")

    messages.success(request, f'"{product.title}" je objavljen i vidljiv kupcima.')

    if request.headers.get("X-Requested-With") == "XMLHttpRequest":
        return JsonResponse({"status": "success", "message": "Product published."})

    return redirect("seller_products_list")


@login_required
@require_http_methods(["POST"])
def product_unpublish_view(request, product_id):
    """
    Unpublish a product (published to draft).
    """
    seller = _get_seller_or_403(request)
    if not seller:
        raise PermissionDenied

    product = get_object_or_404(Product, id=product_id, seller=seller)
    product.unpublish()

    messages.success(request, f'"{product.title}" je sada nacrt i skriven od kupaca.')

    if request.headers.get("X-Requested-With") == "XMLHttpRequest":
        return JsonResponse({"status": "success", "message": "Product unpublished."})

    return redirect("seller_products_list")


@require_http_methods(["GET"])
def product_public_detail_view(request, product_id):
    """
    Public product detail page (for buyers).
    Shows product images, description, price, seller info, and related products.
    """
    product = get_object_or_404(
        Product.objects.select_related("seller__user").annotate(
            wishlist_count=Count("wishlisted_by")
        ),
        id=product_id,
        status="published",
        is_deleted=False,
        seller__status="active",
    )

    # Get product images
    images = product.images.all().order_by("order")

    # Get related products (same seller, published, excluding current product)
    related_products = (
        product.seller.products.filter(status="published")
        .exclude(id=product.id)
        .order_by("-created_at")[:6]
    )

    is_owner = (
        request.user.is_authenticated and product.seller.user_id == request.user.id
    )
    in_wishlist = (
        request.user.is_authenticated
        and product.wishlisted_by.filter(user=request.user).exists()
    )
    vid = None if is_owner else record_view(request, product)

    context = {
        "product": product,
        "images": images,
        "related_products": related_products,
        "page_title": product.title,
        "is_owner": is_owner,
        "in_wishlist": in_wishlist,
        "recent_viewers": recent_viewer_count(product.pk, exclude=vid),
    }

    return render(request, "products/product_public_detail.html", context)


@require_http_methods(["GET"])
def category_products_view(request, category_id):
    """
    Browse products in a specific category (public view).
    """
    from .models import ProductCategory

    category = get_object_or_404(ProductCategory, id=category_id)

    # Get search and filter parameters
    search_query = request.GET.get("q", "")
    condition_filter = request.GET.get("condition")
    premijum_only = settings.PRICING_ENABLED and request.GET.get("premijum") == "1"
    sort_by = request.GET.get("sort", "-created_at")

    # Include products from this category and all its subcategories
    products = (
        Product.objects.filter(
            status="published", category_id__in=category.get_all_ids()
        )
        .select_related("condition", "seller__user")
        .prefetch_related("images")
    )

    # Apply search
    if search_query:
        products = products.filter(
            Q(title__icontains=search_query) | Q(description__icontains=search_query)
        )

    # Apply condition filter
    if condition_filter:
        products = products.filter(condition_id=condition_filter)

    # Only products from Premijum sellers
    if premijum_only:
        products = products.filter(seller__tier="premijum")

    # Apply sorting
    if sort_by in ["-created_at", "created_at", "-price", "price", "title"]:
        products = products.order_by(sort_by)
    else:
        products = products.order_by("-created_at")

    # Pagination
    paginator = Paginator(products, 12)
    page_number = request.GET.get("page", 1)
    page_obj = paginator.get_page(page_number)

    # Get conditions for filter
    from .models import ProductCondition

    conditions = ProductCondition.objects.all()

    context = {
        "category": category,
        "page_obj": page_obj,
        "products": page_obj.object_list,
        "search_query": search_query,
        "conditions": conditions,
        "selected_condition": condition_filter,
        "premijum_only": premijum_only,
        "sort_by": sort_by,
        "page_title": f"{category.name} Products",
    }

    return render(request, "products/category.html", context)


@require_http_methods(["GET"])
def products_browse_view(request):
    """
    Browse all published products (public view).
    """
    # Get search and filter parameters
    search_query = request.GET.get("q", "")
    category_filter = request.GET.get("category")
    condition_filter = request.GET.get("condition")
    premijum_only = settings.PRICING_ENABLED and request.GET.get("premijum") == "1"
    sort_by = request.GET.get("sort", "-created_at")

    # Start with published products
    products = (
        Product.objects.filter(status="published")
        .select_related("category", "seller__user")
        .prefetch_related("images")
    )

    # Apply search
    if search_query:
        products = products.filter(
            Q(title__icontains=search_query) | Q(description__icontains=search_query)
        )

    # Apply category filter
    if category_filter:
        products = products.filter(category_id=category_filter)

    # Apply condition filter
    if condition_filter:
        products = products.filter(condition_id=condition_filter)

    # Only products from Premijum sellers
    if premijum_only:
        products = products.filter(seller__tier="premijum")

    # Apply sorting
    if sort_by in ["-created_at", "created_at", "-price", "price", "title"]:
        products = products.order_by(sort_by)
    else:
        products = products.order_by("-created_at")

    # Pagination
    paginator = Paginator(products, 12)  # 12 products per page
    page_number = request.GET.get("page", 1)
    page_obj = paginator.get_page(page_number)

    # Get unique categories and conditions for filters
    from .models import ProductCategory, ProductCondition

    categories = ProductCategory.objects.filter(parent=None).prefetch_related(
        "children"
    )
    conditions = ProductCondition.objects.all()

    context = {
        "page_obj": page_obj,
        "products": page_obj.object_list,
        "search_query": search_query,
        "categories": categories,
        "conditions": conditions,
        "selected_category": category_filter,
        "selected_condition": condition_filter,
        "premijum_only": premijum_only,
        "sort_by": sort_by,
        "page_title": "Browse Products",
    }

    return render(request, "products/browse.html", context)
