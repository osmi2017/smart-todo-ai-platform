from django.urls import path, include
from rest_framework.routers import DefaultRouter
from . import views
from .views_comment import CommentViewSet
from .views_meeting import MeetingViewSet, MeetingActionItemViewSet, MeetingChatMessageViewSet
from .views_file import FileViewSet, StorageNotificationViewSet
from .views_mission import (
    MissionViewSet,
    MissionExpenseViewSet,
    MissionAdvanceViewSet,
    MissionSettlementViewSet,
    MissionHistoryViewSet,
    CompanyMissionSettingsViewSet,
    PerDiemScaleViewSet,
)
from .views_currency import CurrencyListView
from .views_geocode import GeocodeView
from .views_tasks import task_status
from .views_billing import (
    BillingPortalView,
    CheckoutSessionView,
    ConfirmCheckoutView,
    StripeWebhookView,
    SubscriptionView,
)
from .views_parc import (
    VehicleViewSet, VehiclePhotoViewSet, VehicleAssignmentViewSet, VehicleDocumentViewSet,
    MaintenanceViewSet, MaintenanceScheduleViewSet, OdometerReadingViewSet,
    FuelRecordViewSet, DriverProfileViewSet, DriverInfractionViewSet,
    FleetDashboardView,
)

search_view = views.GlobalSearchView.as_view()

router = DefaultRouter()
router.register(r'auth', views.AuthViewSet, basename='auth')
router.register(r'companies', views.CompanyViewSet)
router.register(r'groups', views.CompanyGroupViewSet)
router.register(r'users', views.UserManagementViewSet, basename='user-management')
router.register(r'notifications', views.NotificationViewSet, basename='notification')
router.register(r'projects', views.ProjectViewSet)
router.register(r'milestones', views.MilestoneViewSet)
router.register(r'tasks', views.TaskViewSet)
router.register(r'comments', CommentViewSet)
router.register(r'meetings', MeetingViewSet)
router.register(r'meeting-action-items', MeetingActionItemViewSet)
router.register(r'meeting-chat-messages', MeetingChatMessageViewSet)
router.register(r'files', FileViewSet)
router.register(r'storage-notifications', StorageNotificationViewSet)
router.register(r'missions', MissionViewSet)
router.register(r'mission-expenses', MissionExpenseViewSet)
router.register(r'mission-advances', MissionAdvanceViewSet)
router.register(r'mission-settlements', MissionSettlementViewSet)
router.register(r'mission-history', MissionHistoryViewSet)
router.register(r'mission-settings', CompanyMissionSettingsViewSet)
router.register(r'per-diem-scales', PerDiemScaleViewSet)
router.register(r'vehicles', VehicleViewSet)
router.register(r'vehicle-photos', VehiclePhotoViewSet)
router.register(r'vehicle-assignments', VehicleAssignmentViewSet)
router.register(r'vehicle-documents', VehicleDocumentViewSet)
router.register(r'maintenances', MaintenanceViewSet)
router.register(r'maintenance-schedules', MaintenanceScheduleViewSet)
router.register(r'odometer-readings', OdometerReadingViewSet)
router.register(r'fuel-records', FuelRecordViewSet)
router.register(r'drivers', DriverProfileViewSet)
router.register(r'driver-infractions', DriverInfractionViewSet)
router.register(r'fleet-dashboard', FleetDashboardView, basename='fleet-dashboard')

urlpatterns = [
    path('jobs/<str:task_id>/', task_status, name='task-status'),
    path('search/', search_view, name='global-search'),
    path('currencies/', CurrencyListView.as_view(), name='currency-list'),
    path('geocode/', GeocodeView.as_view(), name='geocode'),
    path('billing/subscription/', SubscriptionView.as_view(), name='billing-subscription'),
    path('billing/checkout/', CheckoutSessionView.as_view(), name='billing-checkout'),
    path('billing/portal/', BillingPortalView.as_view(), name='billing-portal'),
    path('billing/confirm/', ConfirmCheckoutView.as_view(), name='billing-confirm'),
    path('billing/webhook/', StripeWebhookView.as_view(), name='billing-webhook'),
    path('', include(router.urls)),
]
