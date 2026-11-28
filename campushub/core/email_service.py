"""SMTP email helper for CampusHub verification emails."""

from email.message import EmailMessage
import smtplib
from flask import current_app


def send_otp_email(receiver_email, otp):
    """Send a 6-digit registration verification OTP via Gmail SMTP."""
    sender_email = current_app.config.get("SMTP_EMAIL")
    sender_password = current_app.config.get("SMTP_PASSWORD")

    if not sender_email or not sender_password:
        raise ValueError("Email credentials are not configured.")

    message = EmailMessage()
    message["Subject"] = "CampusHub - Email Verification OTP"
    message["From"] = sender_email
    message["To"] = receiver_email

    message.set_content(f"""
Hello,

Your CampusHub verification OTP is: {otp}

This OTP is valid for 10 minutes.

If you did not request this, please ignore this email.

Regards,
CampusHub Team
""")

    with smtplib.SMTP("smtp.gmail.com", 587) as server:
        server.starttls()
        server.login(sender_email, sender_password)
        server.send_message(message)
