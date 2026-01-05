from django.urls import path
from . import views

urlpatterns = [
    # LOGIN
    path("", views.login_view, name="login"),
    path("logout/", views.logout_view, name="logout"),

    # ADMIN
    path("Dadmin/dashboard/", views.Dadmin_dashboard, name="admin_dashboard"),
    path("Dadmin/etudiants/", views.Dadmin_etudiants, name="admin_etudiants"),
    path("Dadmin/absences/", views.Dadmin_absences, name="admin_absences"),
    path('absences/', views.Dadmin_absences, name='absences'),
    path('modifier-justification/', views.modifier_justification, name='modifier_justification'),
    path("Dadmin/presences/", views.Dadmin_presences, name="admin_presences"),
    path("Dadmin/emploi/", views.Dadmin_emploi, name="Dadmin_emploi"),
    path("Dadmin/emploi-gestion/", views.Dadmin_emploi_gestion, name="Dadmin_emploi_gestion"),
    path("Dadmin/stats/", views.Dadmin_stats, name="admin_stats"),
    path("Dadmin/operations/", views.Dadmin_operations, name="admin_operations"),

    # SURVEILLANT
    path("surveillant/dashboard/", views.surveillant_dashboard, name="surveillant_dashboard"),
    path("surveillant/saisie/", views.surveillant_saisie, name="surveillant_saisie"),
    path("surveillant/saisie/detail/", views.surveillant_saisie_detail, name="surveillant_saisie_detail"),
    path("surveillant/rapports/", views.surveillant_rapports, name="surveillant_rapports"),
]
