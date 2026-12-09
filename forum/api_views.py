from django.http import HttpRequest
from django.shortcuts import get_object_or_404

from rest_framework import status
from rest_framework.authentication import SessionAuthentication, TokenAuthentication
from rest_framework.decorators import (
    api_view, authentication_classes, permission_classes,
)
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from forum.models import Post, Comment
from forum.serializers import PostSerializer, CommentSerializer
from forum.permissions import IsPostOwnerOrReadOnly, IsCommentOwnerOrReadOnly

# ----------
# Post Views
# ----------
@api_view(["GET", "POST"])
# @authentication_classes([SessionAuthentication, TokenAuthentication])
# @permission_classes([IsAuthenticated])
def post_list(request: HttpRequest):
    if request.method == "GET":
        all_post = Post.objects.prefetch_related("liked", "bookmarked").order_by("-created_at", "-id")
        all_post = all_post.filter(author__isnull=False) # Hanya untuk sementara

        serialized_data = PostSerializer(
            all_post, many=True, context={"request" : request}
        )
        return Response(serialized_data.data, status=status.HTTP_200_OK)

    deserialized_input = PostSerializer(
        data=request.data, context={"request": request}
    )
    deserialized_input.is_valid(raise_exception=True)
    deserialized_input.save(author=request.user)
    return Response(deserialized_input.data, status=status.HTTP_201_CREATED)

@api_view(["GET", "PUT", "PATCH", "DELETE"])
# @authentication_classes([SessionAuthentication, TokenAuthentication])
# @permission_classes([IsPostOwnerOrReadOnly])
def post_detail(request: HttpRequest, post_id):
    post = get_object_or_404(Post.objects.prefetch_related("liked", "bookmarked"), pk=post_id)

    if request.method == "GET":
        serialized_data = PostSerializer(
            post, context={"request":request}
        )
        return Response(serialized_data.data, status=status.HTTP_200_OK)

    if request.method == "DELETE":
        post.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

    deserialized_input = PostSerializer(
        post, data=request.data, partial=request.method == "PATCH", context={"request":request}
    )
    deserialized_input.is_valid(raise_exception=True)
    deserialized_input.save()
    return Response(deserialized_input.data, status=status.HTTP_200_OK)


@api_view(["POST"])
# @authentication_classes([SessionAuthentication, TokenAuthentication])
# @permission_classes([IsAuthenticated])
def like_post(request: HttpRequest, post_id):
    post = get_object_or_404(Post.objects.prefetch_related("liked"), pk=post_id)

    if post.liked.filter(pk=request.user.pk).exists():
        post.liked.remove(request.user)
    else:
        post.liked.add(request.user)
    
    return Response(status=status.HTTP_200_OK)

def bookmark_post(request: HttpRequest, post_id):
    post = get_object_or_404(Post.objects.all(), pk=post_id)

    if post.bookmarked.filter(pk=request.user.pk).exists():
        post.bookmarked.remove(request.user)
    else:
        post.bookmarked.add(request.user)

    return Response(status=status.HTTP_200_OK)

@api_view(["GET"])
# @authentication_classes([SessionAuthentication, TokenAuthentication])
# @permission_classes([IsAuthenticated])
def users_post(request: HttpRequest):
    posts = Post.objects.prefetch_related("liked", "bookmarked").filter(author=request.user)
    serialized_data = PostSerializer(
        posts, many=True, context={"request" : request}
    )
    return Response(serialized_data.data, status=status.HTTP_200_OK)

@api_view(["GET"])
# @authentication_classes([SessionAuthentication, TokenAuthentication])
# @permission_classes([IsAuthenticated])
def users_liked_post(request: HttpRequest):
    posts = Post.objects.prefetch_related("liked", "bookmarked").filter(liked=request.user)
    serialized_data = PostSerializer(
        posts, many=True, context={"request" : request}
    )
    return Response(serialized_data.data, status=status.HTTP_200_OK)

@api_view(["GET"])
# @authentication_classes([SessionAuthentication, TokenAuthentication])
# @permission_classes([IsAuthenticated])
def users_bookmarked_post(request: HttpRequest):
    posts = Post.objects.prefetch_related("liked", "bookmarked").filter(bookmarked=request.user)
    serialized_data = PostSerializer(
        posts, many=True, context={"request" : request}
    )
    return Response(serialized_data.data, status=status.HTTP_200_OK)


# -------------
# Comment Views
# -------------
@api_view(["GET", "POST"])
# @authentication_classes([SessionAuthentication, TokenAuthentication])
# @permission_classes([IsAuthenticated])
def comment_list(request: HttpRequest, post_id):
    post = get_object_or_404(Post.objects.prefetch_related("liked"), pk=post_id)
    if request.method == "GET":
        comments = post.post_comments.all()
        comments = comments.filter(user__isnull=False)   # Hanya untuk sementara

        serialized_data = CommentSerializer(
            comments, many=True, context={"request" : request}
        )
        return Response(serialized_data.data, status=status.HTTP_200_OK)

    deserialized_input = CommentSerializer(
        data=request.data, context={"request": request}
    )
    deserialized_input.is_valid(raise_exception=True)
    deserialized_input.save(user=request.user, commented_at=post)
    return Response(deserialized_input.data, status=status.HTTP_201_CREATED)

@api_view(["PUT", "PATCH", "DELETE"])
# @authentication_classes([SessionAuthentication, TokenAuthentication])
# @permission_classes([IsCommentOwnerOrReadOnly])
def update_comment(request: HttpRequest, comment_id):
    comment = get_object_or_404(Comment.objects.all(), pk=comment_id)

    if request.method == "DELETE":
        comment.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

    deserialized_input = CommentSerializer(
        comment, data=request.data, partial=request.method == "PATCH", context={"request":request}
    )
    deserialized_input.is_valid(raise_exception=True)
    deserialized_input.save()
    return Response(deserialized_input.data, status=status.HTTP_200_OK)