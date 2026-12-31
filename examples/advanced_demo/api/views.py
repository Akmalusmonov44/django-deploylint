"""Synthetic fixture only. Not served or executed by the scanner."""
from rest_framework.views import APIView
from rest_framework.permissions import AllowAny
from rest_framework import serializers

class DemoView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

class DemoSerializer(serializers.ModelSerializer):
    class Meta:
        fields = "__all__"
