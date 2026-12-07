from django.urls import path

from . import dashboard_views, projection_views, views


app_name = "live_qa"

urlpatterns = [
    path("live/<uuid:public_id>/ask/", views.ask, name="ask"),
    path("live/<uuid:public_id>/status/", views.attendee_status, name="attendee_status"),
    path("live/<uuid:public_id>/receipt/", views.attendee_receipt, name="attendee_receipt"),
    path("live/<uuid:public_id>/feed/", views.feed, name="feed"),
    path("live/<uuid:public_id>/feed/data/", views.feed_data, name="feed_data"),
    path("manage/live/", views.management_index, name="index"),
    path("manage/live/dashboard/", dashboard_views.dashboard, name="dashboard"),
    path("manage/live/dashboard/new/", dashboard_views.session_form, name="dashboard_create"),
    path("manage/live/dashboard/<int:session_id>/", dashboard_views.workspace, name="workspace"),
    path("manage/live/dashboard/<int:session_id>/settings/", dashboard_views.session_form, name="dashboard_edit"),
    path("manage/live/dashboard/<int:session_id>/delete/", dashboard_views.session_delete, name="dashboard_delete"),
    path("manage/live/new/", views.session_create, name="session_create"),
    path("manage/live/<int:session_id>/", views.session_detail, name="session_detail"),
    path("manage/live/<int:session_id>/present/", projection_views.present, name="present"),
    path("manage/live/<int:session_id>/qr.png", projection_views.qr_download, name="qr_download"),
    path("manage/live/<int:session_id>/edit/", views.session_edit, name="session_edit"),
    path("manage/live/<int:session_id>/status/", views.session_status, name="session_status"),
    path("manage/live/<int:session_id>/assignments/", views.assignment_change, name="assignment_change"),
    path("manage/live/<int:session_id>/members/", dashboard_views.members, name="member_search"),
    path("manage/live/<int:session_id>/questions/<uuid:question_id>/action/", views.question_action, name="question_action"),
]
