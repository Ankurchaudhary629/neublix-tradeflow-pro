# services/email_service.py
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from flask import current_app
import os

class EmailService:
    @staticmethod
    def send_email(to, subject, body, html_body=None):
        """
        Send email notification
        
        Args:
            to: Recipient email address
            subject: Email subject
            body: Plain text body
            html_body: HTML body (optional)
        """
        try:
            # Create message
            msg = MIMEMultipart('alternative')
            msg['Subject'] = subject
            msg['From'] = current_app.config['MAIL_DEFAULT_SENDER']
            msg['To'] = to
            
            # Attach plain text body
            part1 = MIMEText(body, 'plain')
            msg.attach(part1)
            
            # Attach HTML body if provided
            if html_body:
                part2 = MIMEText(html_body, 'html')
                msg.attach(part2)
            
            # Send email
            with smtplib.SMTP(current_app.config['MAIL_SERVER'], 
                            current_app.config['MAIL_PORT']) as server:
                server.starttls()
                server.login(current_app.config['MAIL_USERNAME'],
                           current_app.config['MAIL_PASSWORD'])
                server.send_message(msg)
            
            current_app.logger.info(f"Email sent to {to}: {subject}")
            return True
            
        except Exception as e:
            current_app.logger.error(f"Failed to send email to {to}: {str(e)}")
            return False

# Convenience function
def send_email(to, subject, body, html_body=None):
    return EmailService.send_email(to, subject, body, html_body)