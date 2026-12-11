"""Multi-channel notification delivery with pluggable real provider adapters."""

from __future__ import annotations

import logging
import smtplib
import uuid
from dataclasses import dataclass
from email.message import EmailMessage
from typing import Protocol

import boto3
import httpx
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.base import utcnow
from app.db.models.notification import Notification, NotificationChannel, NotificationStatus

logger = logging.getLogger("civicpulse.notifications")


@dataclass
class DeliveryResult:
    status: NotificationStatus
    provider_name: str
    provider_message_id: str | None = None
    error_message: str | None = None


class SMSAdapter(Protocol):
    def send_sms(self, phone: str, message: str) -> DeliveryResult: ...


class EmailAdapter(Protocol):
    def send_email(self, to_email: str, subject: str, body: str) -> DeliveryResult: ...


class PushAdapter(Protocol):
    def send_push(self, device_token_or_topic: str, title: str, body: str) -> DeliveryResult: ...


class WhatsAppAdapter(Protocol):
    def send_whatsapp(self, phone: str, message: str) -> DeliveryResult: ...


class SandboxSMSAdapter:
    def send_sms(self, phone: str, message: str) -> DeliveryResult:
        logger.info("Sandbox SMS logged (not transmitted externally) to ***%s", phone[-4:])
        return DeliveryResult(
            status=NotificationStatus.SANDBOX_LOGGED,
            provider_name="sandbox_sms",
            provider_message_id=f"sbx-sms-{uuid.uuid4().hex[:12]}",
        )


class MSG91SMSAdapter:
    def __init__(self, api_key: str, sender_id: str) -> None:
        self.api_key = api_key
        self.sender_id = sender_id

    def send_sms(self, phone: str, message: str) -> DeliveryResult:
        if not self.api_key:
            return DeliveryResult(
                status=NotificationStatus.FAILED,
                provider_name="msg91",
                error_message="SMS_API_KEY is not configured for MSG91",
            )
        try:
            resp = httpx.post(
                "https://control.msg91.com/api/v5/flow/",
                headers={"authkey": self.api_key, "Content-Type": "application/json"},
                json={"sender": self.sender_id, "mobiles": phone, "message": message},
                timeout=10.0,
            )
            resp.raise_for_status()
            data = resp.json()
            return DeliveryResult(
                status=NotificationStatus.SENT,
                provider_name="msg91",
                provider_message_id=str(data.get("request_id", "")),
            )
        except Exception as exc:
            return DeliveryResult(
                status=NotificationStatus.FAILED,
                provider_name="msg91",
                error_message=str(exc),
            )


class TwilioSMSAdapter:
    def __init__(self, account_sid: str, auth_token: str, from_number: str) -> None:
        self.account_sid = account_sid
        self.auth_token = auth_token
        self.from_number = from_number

    def send_sms(self, phone: str, message: str) -> DeliveryResult:
        if not (self.account_sid and self.auth_token and self.from_number):
            return DeliveryResult(
                status=NotificationStatus.FAILED,
                provider_name="twilio",
                error_message="Twilio credentials (SID/token/from_number) not configured",
            )
        try:
            resp = httpx.post(
                f"https://api.twilio.com/2010-04-01/Accounts/{self.account_sid}/Messages.json",
                auth=(self.account_sid, self.auth_token),
                data={"From": self.from_number, "To": phone, "Body": message},
                timeout=10.0,
            )
            resp.raise_for_status()
            data = resp.json()
            return DeliveryResult(
                status=NotificationStatus.SENT,
                provider_name="twilio",
                provider_message_id=data.get("sid"),
            )
        except Exception as exc:
            return DeliveryResult(
                status=NotificationStatus.FAILED,
                provider_name="twilio",
                error_message=str(exc),
            )


class WebhookSMSAdapter:
    def __init__(self, webhook_url: str, api_key: str) -> None:
        self.webhook_url = webhook_url
        self.api_key = api_key

    def send_sms(self, phone: str, message: str) -> DeliveryResult:
        if not self.webhook_url:
            return DeliveryResult(
                status=NotificationStatus.FAILED,
                provider_name="sms_webhook",
                error_message="SMS_WEBHOOK_URL is not configured",
            )
        try:
            headers = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}
            resp = httpx.post(
                self.webhook_url,
                headers=headers,
                json={"to": phone, "message": message},
                timeout=10.0,
            )
            resp.raise_for_status()
            return DeliveryResult(
                status=NotificationStatus.SENT,
                provider_name="sms_webhook",
                provider_message_id=resp.headers.get("X-Message-Id"),
            )
        except Exception as exc:
            return DeliveryResult(
                status=NotificationStatus.FAILED,
                provider_name="sms_webhook",
                error_message=str(exc),
            )


class SandboxEmailAdapter:
    def send_email(self, to_email: str, subject: str, body: str) -> DeliveryResult:
        logger.info("Sandbox Email logged (not transmitted externally) subject=%s", subject)
        return DeliveryResult(
            status=NotificationStatus.SANDBOX_LOGGED,
            provider_name="sandbox_email",
            provider_message_id=f"sbx-email-{uuid.uuid4().hex[:12]}",
        )


class SMTPEmailAdapter:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def send_email(self, to_email: str, subject: str, body: str) -> DeliveryResult:
        if not self.settings.smtp_host:
            return DeliveryResult(
                status=NotificationStatus.FAILED,
                provider_name="smtp",
                error_message="SMTP_HOST is not configured",
            )
        try:
            msg = EmailMessage()
            msg["Subject"] = subject
            msg["From"] = self.settings.email_from
            msg["To"] = to_email
            msg.set_content(body)

            with smtplib.SMTP(self.settings.smtp_host, self.settings.smtp_port, timeout=10) as srv:
                if self.settings.smtp_use_tls:
                    srv.starttls()
                if self.settings.smtp_username and self.settings.smtp_password:
                    srv.login(self.settings.smtp_username, self.settings.smtp_password)
                srv.send_message(msg)

            return DeliveryResult(
                status=NotificationStatus.SENT,
                provider_name="smtp",
                provider_message_id=msg.get("Message-ID"),
            )
        except Exception as exc:
            return DeliveryResult(
                status=NotificationStatus.FAILED,
                provider_name="smtp",
                error_message=str(exc),
            )


class SESEmailAdapter:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def send_email(self, to_email: str, subject: str, body: str) -> DeliveryResult:
        try:
            client = boto3.client("ses", region_name=self.settings.s3_region)
            resp = client.send_email(
                Source=self.settings.email_from,
                Destination={"ToAddresses": [to_email]},
                Message={
                    "Subject": {"Data": subject, "Charset": "UTF-8"},
                    "Body": {"Text": {"Data": body, "Charset": "UTF-8"}},
                },
            )
            return DeliveryResult(
                status=NotificationStatus.SENT,
                provider_name="aws_ses",
                provider_message_id=resp.get("MessageId"),
            )
        except Exception as exc:
            return DeliveryResult(
                status=NotificationStatus.FAILED,
                provider_name="aws_ses",
                error_message=str(exc),
            )


class SandboxPushAdapter:
    def send_push(self, device_token_or_topic: str, title: str, body: str) -> DeliveryResult:
        logger.info("Sandbox Push logged (not transmitted externally) title=%s", title)
        return DeliveryResult(
            status=NotificationStatus.SANDBOX_LOGGED,
            provider_name="sandbox_push",
            provider_message_id=f"sbx-push-{uuid.uuid4().hex[:12]}",
        )


class FCMPushAdapter:
    def __init__(self, project_id: str, service_account_path: str) -> None:
        self.project_id = project_id
        self.service_account_path = service_account_path

    def send_push(self, device_token_or_topic: str, title: str, body: str) -> DeliveryResult:
        if not (self.project_id and self.service_account_path):
            return DeliveryResult(
                status=NotificationStatus.FAILED,
                provider_name="fcm",
                error_message="FCM_PROJECT_ID and FCM_SERVICE_ACCOUNT_JSON_PATH are required",
            )
        return DeliveryResult(
            status=NotificationStatus.FAILED,
            provider_name="fcm",
            error_message=(
                "FCM live OAuth2 signing requires google-auth credentials installed and "
                "configured in target deployment environment."
            ),
        )


def get_sms_adapter(settings: Settings | None = None) -> SMSAdapter:
    cfg = settings or get_settings()
    if cfg.sms_provider == "msg91":
        return MSG91SMSAdapter(cfg.sms_api_key, cfg.sms_sender_id)
    if cfg.sms_provider == "twilio":
        return TwilioSMSAdapter(
            cfg.twilio_account_sid, cfg.twilio_auth_token, cfg.twilio_from_number
        )
    if cfg.sms_provider == "webhook":
        return WebhookSMSAdapter(cfg.sms_webhook_url, cfg.sms_api_key)
    return SandboxSMSAdapter()


def get_email_adapter(settings: Settings | None = None) -> EmailAdapter:
    cfg = settings or get_settings()
    if cfg.email_provider == "smtp":
        return SMTPEmailAdapter(cfg)
    if cfg.email_provider == "ses":
        return SESEmailAdapter(cfg)
    return SandboxEmailAdapter()


def get_push_adapter(settings: Settings | None = None) -> PushAdapter:
    cfg = settings or get_settings()
    if cfg.push_provider == "fcm":
        return FCMPushAdapter(cfg.fcm_project_id, cfg.fcm_service_account_json_path)
    return SandboxPushAdapter()


class SandboxWhatsAppAdapter:
    def send_whatsapp(self, phone: str, message: str) -> DeliveryResult:
        logger.info("Sandbox WhatsApp logged (not transmitted) to ***%s", phone[-4:])
        return DeliveryResult(
            status=NotificationStatus.SANDBOX_LOGGED,
            provider_name="sandbox_whatsapp",
            provider_message_id=f"sbx-wa-{uuid.uuid4().hex[:12]}",
        )


class MetaCloudWhatsAppAdapter:
    def __init__(self, api_token: str, phone_number_id: str) -> None:
        self.api_token = api_token
        self.phone_number_id = phone_number_id

    def send_whatsapp(self, phone: str, message: str) -> DeliveryResult:
        if not (self.api_token and self.phone_number_id):
            return DeliveryResult(
                status=NotificationStatus.FAILED,
                provider_name="meta_whatsapp",
                error_message="WHATSAPP_API_TOKEN and WHATSAPP_PHONE_NUMBER_ID are required",
            )
        try:
            resp = httpx.post(
                f"https://graph.facebook.com/v20.0/{self.phone_number_id}/messages",
                headers={
                    "Authorization": f"Bearer {self.api_token}",
                    "Content-Type": "application/json",
                },
                json={
                    "messaging_product": "whatsapp",
                    "to": phone.lstrip("+"),
                    "type": "text",
                    "text": {"body": message},
                },
                timeout=10.0,
            )
            resp.raise_for_status()
            data = resp.json()
            msgs = data.get("messages") or [{}]
            return DeliveryResult(
                status=NotificationStatus.SENT,
                provider_name="meta_whatsapp",
                provider_message_id=msgs[0].get("id"),
            )
        except Exception as exc:
            return DeliveryResult(
                status=NotificationStatus.FAILED,
                provider_name="meta_whatsapp",
                error_message=str(exc),
            )


class TwilioWhatsAppAdapter:
    def __init__(self, account_sid: str, auth_token: str, from_number: str) -> None:
        self.account_sid = account_sid
        self.auth_token = auth_token
        self.from_number = from_number

    def send_whatsapp(self, phone: str, message: str) -> DeliveryResult:
        if not (self.account_sid and self.auth_token and self.from_number):
            return DeliveryResult(
                status=NotificationStatus.FAILED,
                provider_name="twilio_whatsapp",
                error_message="Twilio WhatsApp credentials not configured",
            )
        try:
            from_wa = (
                self.from_number
                if self.from_number.startswith("whatsapp:")
                else f"whatsapp:{self.from_number}"
            )
            to_wa = phone if phone.startswith("whatsapp:") else f"whatsapp:{phone}"
            resp = httpx.post(
                f"https://api.twilio.com/2010-04-01/Accounts/{self.account_sid}/Messages.json",
                auth=(self.account_sid, self.auth_token),
                data={"From": from_wa, "To": to_wa, "Body": message},
                timeout=10.0,
            )
            resp.raise_for_status()
            return DeliveryResult(
                status=NotificationStatus.SENT,
                provider_name="twilio_whatsapp",
                provider_message_id=resp.json().get("sid"),
            )
        except Exception as exc:
            return DeliveryResult(
                status=NotificationStatus.FAILED,
                provider_name="twilio_whatsapp",
                error_message=str(exc),
            )


class WebhookWhatsAppAdapter:
    def __init__(self, webhook_url: str, api_token: str) -> None:
        self.webhook_url = webhook_url
        self.api_token = api_token

    def send_whatsapp(self, phone: str, message: str) -> DeliveryResult:
        if not self.webhook_url:
            return DeliveryResult(
                status=NotificationStatus.FAILED,
                provider_name="whatsapp_webhook",
                error_message="WHATSAPP_WEBHOOK_URL is not configured",
            )
        try:
            headers = {"Authorization": f"Bearer {self.api_token}"} if self.api_token else {}
            resp = httpx.post(
                self.webhook_url,
                headers=headers,
                json={"to": phone, "message": message, "channel": "WHATSAPP"},
                timeout=10.0,
            )
            resp.raise_for_status()
            return DeliveryResult(
                status=NotificationStatus.SENT,
                provider_name="whatsapp_webhook",
                provider_message_id=resp.headers.get("X-Message-Id"),
            )
        except Exception as exc:
            return DeliveryResult(
                status=NotificationStatus.FAILED,
                provider_name="whatsapp_webhook",
                error_message=str(exc),
            )


def get_whatsapp_adapter(settings: Settings | None = None) -> WhatsAppAdapter:
    cfg = settings or get_settings()
    if cfg.whatsapp_provider == "meta_cloud":
        return MetaCloudWhatsAppAdapter(cfg.whatsapp_api_token, cfg.whatsapp_phone_number_id)
    if cfg.whatsapp_provider == "twilio_whatsapp":
        return TwilioWhatsAppAdapter(
            cfg.twilio_account_sid,
            cfg.twilio_auth_token,
            cfg.whatsapp_from_number or cfg.twilio_from_number,
        )
    if cfg.whatsapp_provider == "webhook":
        return WebhookWhatsAppAdapter(cfg.whatsapp_webhook_url, cfg.whatsapp_api_token)
    return SandboxWhatsAppAdapter()


def dispatch_notification(
    db: Session,
    *,
    user_id: uuid.UUID | None,
    complaint_id: uuid.UUID | None,
    channel: NotificationChannel,
    subject: str,
    body: str,
    recipient_address: str | None = None,
) -> Notification:
    """Persist and dispatch a notification via configured channel adapter."""
    now = utcnow()
    if channel == NotificationChannel.IN_APP:
        record = Notification(
            user_id=user_id,
            complaint_id=complaint_id,
            channel=channel.value,
            recipient_address=str(user_id) if user_id else None,
            subject=subject,
            body=body,
            status=NotificationStatus.DELIVERED.value,
            provider_name="in_app_db",
            sent_at=now,
        )
        db.add(record)
        db.flush()
        return record

    if channel == NotificationChannel.SMS:
        res = get_sms_adapter().send_sms(recipient_address or "", body)
    elif channel == NotificationChannel.EMAIL:
        res = get_email_adapter().send_email(recipient_address or "", subject, body)
    elif channel == NotificationChannel.WHATSAPP:
        res = get_whatsapp_adapter().send_whatsapp(recipient_address or "", body)
    else:
        res = get_push_adapter().send_push(recipient_address or "topic:citizen", subject, body)

    record = Notification(
        user_id=user_id,
        complaint_id=complaint_id,
        channel=channel.value,
        recipient_address=recipient_address,
        subject=subject,
        body=body,
        status=res.status.value,
        provider_name=res.provider_name,
        provider_message_id=res.provider_message_id,
        error_message=res.error_message,
        sent_at=now if res.status != NotificationStatus.FAILED else None,
    )
    db.add(record)
    db.flush()
    return record
