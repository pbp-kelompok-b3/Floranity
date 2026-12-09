from django.utils.html import strip_tags
from rest_framework import serializers

from forum.models import Post, Comment

class PostSerializer(serializers.ModelSerializer):
    author_username = serializers.CharField(source="author.username", read_only=True)
    likes_count = serializers.SerializerMethodField()
    is_user_likes = serializers.SerializerMethodField()
    is_user_bookmarks = serializers.SerializerMethodField()
    class Meta:
        model = Post
        fields = [
            "id", "author", "post_title", "post_body", "tag", "created_at", 
            "author_username", "likes_count", "is_user_likes", "is_user_bookmarks"
        ]
        read_only_fields = ["id", "author", "likes_count", "is_user_likes", "is_user_bookmarks", "created_at", "author_username"]

    def validate_post_title(self, value):
        cleaned_value = strip_tags(value).strip()
        if not cleaned_value:
            raise serializers.ValidationError("Post title can't be empty!")
        
        return cleaned_value
    
    def validate_post_body(self, value):
        cleaned_value = strip_tags(value).strip()
        if not cleaned_value:
            raise serializers.ValidationError("Post body can't be empty!")
        
        return cleaned_value

    def get_likes_count(self, obj):
        return obj.liked.count()

    def get_is_user_likes(self, obj):
        request = self.context.get("request")
        if request is None or not request.user.is_authenticated:
            return False

        return request.user in obj.liked.all()

    def get_is_user_bookmarks(self, obj):
        request = self.context.get("request")
        if request is None or not request.user.is_authenticated:
            return False

        return request.user in obj.bookmarked.all()

class CommentSerializer(serializers.ModelSerializer):
    user_username = serializers.CharField(source="user.username", default="Anonymous")
    class Meta:
        model = Comment
        fields = [
            "id", "user", "created_at", "comment_body", "commented_at", "user_username"
        ]
        read_only_fields = ["id", "user", "created_at", "user_username"]

    def validate_comment_body(self, value):
        cleaned_value = strip_tags(value).strip()
        if not cleaned_value:
            raise serializers.ValidationError("Comment body can't be empty!")

        return cleaned_value