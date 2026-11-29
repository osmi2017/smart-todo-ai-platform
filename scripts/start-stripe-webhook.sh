#!/usr/bin/env bash
# Forward Stripe test webhooks to the local backend.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
KEY_FILE="${STRIPE_SECRET_KEY_HOST_FILE:-/home/soro/Documents/stripe.txt}"

if [[ ! -f "$KEY_FILE" ]]; then
  echo "Stripe key file not found: $KEY_FILE" >&2
  exit 1
fi

export STRIPE_API_KEY="$(tr -d '\r\n' < "$KEY_FILE")"

exec stripe listen \
  --forward-to http://localhost:8000/api/billing/webhook/ \
  --events checkout.session.completed,customer.subscription.created,customer.subscription.updated,customer.subscription.deleted,invoice.payment_failed \
  --skip-update
