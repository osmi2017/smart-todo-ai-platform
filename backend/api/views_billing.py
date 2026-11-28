from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Subscription

GIGABYTE = 1024 * 1024 * 1024

PLAN_LIMITS = {
    'starter': {'storage_limit_bytes': 1 * GIGABYTE, 'ai_minutes_quota': 0},
    'team': {'storage_limit_bytes': 10 * GIGABYTE, 'ai_minutes_quota': 300},
    'business': {'storage_limit_bytes': 100 * GIGABYTE, 'ai_minutes_quota': 1500},
}


class SubscriptionView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        company = request.user.company
        if not company:
            return Response(
                {'detail': 'No company is associated with this account.'},
                status=status.HTTP_404_NOT_FOUND,
            )

        subscription = Subscription.objects.filter(company=company).first()
        if not subscription:
            return Response(
                {'detail': 'No subscription found for this company.'},
                status=status.HTTP_404_NOT_FOUND,
            )

        limits = PLAN_LIMITS.get(subscription.plan, {})
        return Response({
            'plan': subscription.plan,
            'status': subscription.status,
            'current_period_end': subscription.current_period_end,
            'storage_used': company.storage_used,
            'storage_limit_bytes': limits.get('storage_limit_bytes'),
            'ai_minutes_used': 0,
            'ai_minutes_quota': limits.get('ai_minutes_quota'),
        })
