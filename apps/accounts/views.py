from drf_spectacular.utils import extend_schema
from rest_framework import generics, permissions
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from .serializers import RegisterSerializer, UserSerializer


@extend_schema(tags=["Auth"], summary="Register a new customer account")
class RegisterView(generics.CreateAPIView):
    serializer_class = RegisterSerializer
    permission_classes = [permissions.AllowAny]
    authentication_classes = []


@extend_schema(tags=["Auth"], summary="Obtain JWT access and refresh token pair")
class LoginView(TokenObtainPairView):
    permission_classes = [permissions.AllowAny]


@extend_schema(tags=["Auth"], summary="Refresh JWT access token")
class RefreshTokenView(TokenRefreshView):
    permission_classes = [permissions.AllowAny]


@extend_schema(tags=["Auth"], summary="Retrieve or update current user profile")
class MeView(generics.RetrieveUpdateAPIView):
    serializer_class = UserSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_object(self):
        return self.request.user
