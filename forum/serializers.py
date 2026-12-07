from django.utils.html import strip_tags
from rest_framework import serializers

from forum.models import Post, Comment

class PostSerializer(serializers.ModelSerializer):
    class Meta:
        likes_count = serializers.SerializerMethodField()
        is_liked = serializers.SerializerMethodField()

        model = Post
        fields = [
            "id", "author", "post_title", "post_body", "tag", "created_at", 
            "likes_count", "is_liked"
        ]
        read_only_fields = ["id", "author", "likes_count", "is_liked", "created_at"]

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

    def get_is_liked(self, obj):
        request = self.context.get("request")
        if request is None or not request.user.is_authenticated:
            return False

        return request.user in obj.liked.all()


class CommentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Comment
        fields = [
            "id", "user", "created_at", "comment_body", "commented_at"
        ]
        read_only_fields = ["id", "user", "created_at"]

    def validate_comment_body(self, value):
        cleaned_value = strip_tags(value).strip()
        if not cleaned_value:
            raise serializers.ValidationError("Comment body can't be empty!")

        return cleaned_value