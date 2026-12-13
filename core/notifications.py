from django.contrib.auth import get_user_model

from .models import Notification


def notify_users(
    users,
    *,
    title,
    message,
    actor=None,
    target_url="",
    category="update",
    related_object=None,
):
    """Create one notification for each distinct active recipient account."""
    recipients = {}
    for user in users:
        user_id = getattr(user, "pk", None)
        if not user_id:
            continue
        if actor and user_id == actor.pk:
            continue
        recipients[user_id] = user

    if not recipients:
        return 0

    related_model = related_id = ""
    if related_object is not None and getattr(related_object, "pk", None):
        related_model = related_object._meta.label
        related_id = str(related_object.pk)

    Notification.objects.bulk_create([
        Notification(
            recipient=user,
            actor=actor if getattr(actor, "pk", None) else None,
            title=title[:160],
            message=message[:600],
            target_url=target_url[:500],
            category=category,
            related_model=related_model,
            related_id=related_id,
        )
        for user in recipients.values()
    ])
    return len(recipients)


def notify_roles(
    role_names,
    *,
    title,
    message,
    actor=None,
    target_url="",
    category="action",
    related_object=None,
):
    """Notify active accounts in any of the supplied Django auth groups."""
    role_names = tuple(role_names)
    if not role_names:
        return 0

    User = get_user_model()
    users = User.objects.filter(
        is_active=True,
        groups__name__in=role_names,
    ).distinct()
    return notify_users(
        users,
        title=title,
        message=message,
        actor=actor,
        target_url=target_url,
        category=category,
        related_object=related_object,
    )


def notify_user(user, **kwargs):
    """Send a workflow notification to one account when it is active."""
    if user is None:
        return 0
    return notify_users([user], **kwargs)
