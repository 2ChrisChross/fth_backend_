from django.urls import path

from shared.conversations import (
    ConversationBlockView,
    ConversationImageSlotView,
    ConversationMessagesView,
    ConversationMessageView,
    ConversationReadView,
    ConversationReportView,
    ConversationsView,
    MessageImageView,
)


def conversation_patterns(authentication):
    kwargs = {"authentication_classes": [authentication]}
    return [
        path(
            "conversations/", ConversationsView.as_view(**kwargs), name="conversations"
        ),
        path(
            "conversations/<int:conversation_id>/messages/",
            ConversationMessagesView.as_view(**kwargs),
            name="conversation_messages",
        ),
        path(
            "conversations/<int:conversation_id>/messages/<int:message_id>/",
            ConversationMessageView.as_view(**kwargs),
            name="conversation_message",
        ),
        path(
            "conversations/<int:conversation_id>/uploads/",
            ConversationImageSlotView.as_view(**kwargs),
            name="conversation_upload",
        ),
        path(
            "conversations/<int:conversation_id>/images/<int:image_id>/",
            MessageImageView.as_view(**kwargs),
            name="conversation_image",
        ),
        path(
            "conversations/<int:conversation_id>/read/",
            ConversationReadView.as_view(**kwargs),
            name="conversation_read",
        ),
        path(
            "conversations/<int:conversation_id>/block/",
            ConversationBlockView.as_view(**kwargs),
            name="conversation_block",
        ),
        path(
            "conversations/<int:conversation_id>/report/",
            ConversationReportView.as_view(**kwargs),
            name="conversation_report",
        ),
    ]
