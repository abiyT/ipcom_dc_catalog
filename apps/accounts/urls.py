from django.urls import path

from . import views

app_name = "accounts"

urlpatterns = [
    path("sign-in/", views.sign_in, name="sign_in"),
    path("sign-in/code/", views.sign_in_code, name="sign_in_code"),
    path("sign-out/", views.sign_out, name="sign_out"),
    path("account/set-password/", views.set_password, name="set_password"),
    path("account/password/", views.change_password, name="change_password"),
    path("account/two-step/", views.two_step, name="two_step"),
    path("users/", views.users, name="users"),
    path("users/new/", views.user_create, name="user_create"),
    path("users/<int:pk>/role/", views.user_role, name="user_role"),
    path("users/<int:pk>/reset-password/", views.user_reset_password, name="user_reset_password"),
    path("users/<int:pk>/disable/", views.user_disable, name="user_disable"),
    path("users/<int:pk>/enable/", views.user_enable, name="user_enable"),
    path("users/<int:pk>/unlock/", views.user_unlock, name="user_unlock"),
    path("users/<int:pk>/two-step/", views.user_two_step_reset, name="user_two_step_reset"),
    path("users/<int:pk>/api-tokens/", views.user_api_tokens, name="user_api_tokens"),
    path(
        "users/<int:pk>/api-tokens/<int:token_pk>/revoke/",
        views.user_api_token_revoke,
        name="user_api_token_revoke",
    ),
]
