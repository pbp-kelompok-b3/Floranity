from django.urls import path
from forum import api_views

app_name = "forum_api"

urlpatterns = [
    path("posts/", api_views.post_list, name="post_list"),
    path("post/<uuid:post_id>/", api_views.post_detail, name="post_detail"),
    path("post/<uuid:post_id>/", api_views.like_post, name="like_post"),
    path("comments/", api_views.comment_list, name="comment_list"),
    path("comment/<uuid:comment_id>/", api_views.update_comment, name="update_comment")
]