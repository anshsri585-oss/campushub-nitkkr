"""Email helper for CampusHub registration OTP verification.

Supports:
1. Brevo HTTP Email API (recommended for Render Free, which blocks outbound SMTP ports 25/465/587).
   Just set BREVO_API_KEY and SMTP_EMAIL (your verified sender email in Brevo).
2. Gmail SMTP fallback (for local development), with a 15-second timeout so requests never hang.
"""

from email.message import EmailMessage
import smtplib

from flask import current_app
import requests


def _send_via_brevo(api_key, sender_email, receiver_email, otp, purpose="registration"):
    """Send OTP email over HTTPS via Brevo API (works on Render Free without SMTP ports)."""
    is_reset = purpose == "reset"
    subject = (
        "CampusHub - Password Reset OTP"
        if is_reset
        else "CampusHub - Email Verification OTP"
    )
    heading = "CampusHub Password Reset" if is_reset else "CampusHub Email Verification"
    intro = (
        "Use the following One-Time Password (OTP) to reset your CampusHub account password:"
        if is_reset
        else "Use the following One-Time Password (OTP) to complete your NIT Kurukshetra student registration:"
    )

    response = requests.post(
        "https://api.brevo.com/v3/smtp/email",
        headers={
            "accept": "application/json",
            "api-key": api_key,
            "content-type": "application/json",
        },
        json={
            "sender": {
                "name": "CampusHub NIT Kurukshetra",
                "email": sender_email,
            },
            "to": [{"email": receiver_email}],
            "subject": subject,
            "textContent": (
                f"Hello,\n\n"
                f"{intro}\n\n"
                f"OTP: {otp}\n\n"
                f"This OTP is valid for 10 minutes.\n\n"
                f"If you did not request this, please ignore this email.\n\n"
                f"Regards,\n"
                f"CampusHub Team"
            ),
            "htmlContent": (
                f"<div style='font-family:Segoe UI,Arial,sans-serif;max-width:480px;margin:0 auto;padding:24px;border:1px solid #f0dede;border-radius:12px;'>"
                f"<h2 style='color:#a90f1b;margin:0 0 12px;'>{heading}</h2>"
                f"<p style='color:#374151;font-size:15px;'>{intro}</p>"
                f"<div style='font-size:30px;font-weight:800;letter-spacing:6px;color:#a90f1b;background:#fdf2f3;padding:14px 20px;border-radius:10px;text-align:center;margin:18px 0;'>{otp}</div>"
                f"<p style='color:#6b7280;font-size:13px;'>This OTP is valid for 10 minutes. If you did not request this, you can safely ignore this email.</p>"
                f"</div>"
            ),
        },
        timeout=15,
    )
    if response.status_code not in (200, 201, 202):
        raise RuntimeError(f"Brevo API error {response.status_code}: {response.text}")


def send_otp_email(receiver_email, otp, purpose="registration"):
    """Send a 6-digit verification or password-reset OTP via Brevo HTTPS API or Gmail SMTP."""
    brevo_api_key = current_app.config.get("BREVO_API_KEY")
    sender_email = current_app.config.get("SMTP_EMAIL")
    sender_password = current_app.config.get("SMTP_PASSWORD")

    if brevo_api_key:
        if not sender_email:
            raise ValueError("SMTP_EMAIL (verified sender address) is not configured.")
        _send_via_brevo(brevo_api_key, sender_email, receiver_email, otp, purpose=purpose)
        return

    if not sender_email or not sender_password:
        raise ValueError("Email credentials are not configured.")

    is_reset = purpose == "reset"
    message = EmailMessage()
    message["Subject"] = (
        "CampusHub - Password Reset OTP"
        if is_reset
        else "CampusHub - Email Verification OTP"
    )
    message["From"] = sender_email
    message["To"] = receiver_email

    action_label = "password reset" if is_reset else "verification"
    message.set_content(f"""
Hello,

Your CampusHub {action_label} OTP is: {otp}

This OTP is valid for 10 minutes.

If you did not request this, please ignore this email.

Regards,
CampusHub Team
""")

    with smtplib.SMTP("smtp.gmail.com", 587, timeout=15) as server:
        server.starttls()
        server.login(sender_email, sender_password)
        server.send_message(message)
