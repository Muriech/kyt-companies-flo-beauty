from django.urls import path

from . import views

app_name = "catalog"
urlpatterns = [
    path("", views.home, name="home"),
    path("shop/", views.shop, name="shop"),
    path("shop/wholesale/", views.shop, {"wholesale_only": True}, name="wholesale"),
    path("shop/sale/", views.sale, name="sale"),
    path("brands/", views.brands, name="brands"),
    path("brand/<slug:slug>/", views.brand_page, name="brand"),
    path("wishlist/toggle/<int:pk>/", views.wishlist_toggle, name="wishlist_toggle"),
    path("account/wishlist/", views.wishlist, name="wishlist"),
    path("product/alert/", views.stock_alert, name="stock_alert"),
    path("shop/category/<slug:category_slug>/", views.shop, name="category"),
    path("product/<slug:slug>/", views.product_detail, name="product"),
    path("product/<slug:slug>/review/", views.submit_review, name="review"),
]
