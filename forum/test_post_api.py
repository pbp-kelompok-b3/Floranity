from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from forum.models import Post


class ForumPostApiTests(TestCase):
    def test_session_user_can_create_post_without_supplying_author_username(self):
        user = get_user_model().objects.create_user(username="floranity-member")
        self.client.force_login(user)

        response = self.client.post(
            reverse("forum_api:post_list"),
            {
                "post_title": "Merawat monstera",
                "post_body": "Siram saat kering.",
                "tag": "tips",
            },
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 201, response.content)
        payload = response.json()
        self.assertEqual(payload["author_username"], user.username)
        self.assertEqual(Post.objects.get(pk=payload["id"]).author, user)
