from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views.leads import LeadViewSet
from .views.opportunities import OpportunityViewSet
from .views.accounts import AccountViewSet

router = DefaultRouter()
router.register(r'leads', LeadViewSet)
router.register(r'opportunities', OpportunityViewSet)
router.register(r'accounts', AccountViewSet)

urlpatterns = [
    path('', include(router.urls)),
    path('bi/', include('apps.sales.bi.urls')),  # BI de vendas geral
]