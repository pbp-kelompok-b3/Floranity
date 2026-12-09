from django.urls import path
from forum import api_views

app_name = "forum_api"

urlpatterns = [
    path("posts/", api_views.post_list, name="post_list"),
    path("post/<uuid:post_id>/", api_views.post_detail, name="post_detail"),
    path("post/<uuid:post_id>/like/", api_views.like_post, name="like_post"),
    path("post/<uuid:post_id>/bookmark/", api_views.bookmark_post, name="bookmark_post"),
    path("posts/my_post/", api_views.users_post, name="user_post"),
    path("posts/liked_post/", api_views.users_liked_post, name="liked_post"),
    path("posts/bookmarked_post/", api_views.users_bookmarked_post, name="users_bookmarked_post"),
    path("comments/<uuid:post_id>/", api_views.comment_list, name="comment_list"),
    path("comment/<uuid:comment_id>/", api_views.update_comment, name="update_comment")
]