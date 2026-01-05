from django.db import models
from django.contrib.auth.models import AbstractBaseUser, BaseUserManager

# --------------------------
# Table: specialite
# --------------------------
class Specialite(models.Model):
    id_specialite = models.IntegerField(primary_key=True)
    code_specialite = models.CharField(max_length=10, unique=True)
    nom_specialite = models.CharField(max_length=50)

    class Meta:
        db_table = 'specialite'
        managed = False

# --------------------------
# Table: niveau
# --------------------------
class Niveau(models.Model):
    id_niveau = models.IntegerField(primary_key=True)
    code_niveau = models.CharField(max_length=5, unique=True)
    libelle_niveau = models.CharField(max_length=20)

    class Meta:
        db_table = 'niveau'
        managed = False

# --------------------------
# Table: groupe
# --------------------------
class Groupe(models.Model):
    id_groupe = models.IntegerField(primary_key=True)
    code_groupe = models.CharField(max_length=5)
    specialite = models.ForeignKey(Specialite, on_delete=models.PROTECT, db_column='id_specialite')
    niveau = models.ForeignKey(Niveau, on_delete=models.PROTECT, db_column='id_niveau')

    class Meta:
        db_table = 'groupe'
        managed = False

# --------------------------
# Table: etudiant
# --------------------------
class Etudiant(models.Model):
    id_etudiant = models.IntegerField(primary_key=True)
    matricule = models.CharField(max_length=6, unique=True)
    numero_national = models.CharField(max_length=10, unique=True)
    nom_complet = models.CharField(max_length=100)
    email = models.CharField(max_length=100, unique=True)
    etablissement = models.CharField(max_length=20, default='ISCAE')
    groupe = models.ForeignKey(Groupe, on_delete=models.PROTECT, db_column='id_groupe')

    class Meta:
        db_table = 'etudiant'
        managed = False

# --------------------------
# Table: matiere
# --------------------------
class Matiere(models.Model):
    id_matiere = models.IntegerField(primary_key=True)
    code_matiere = models.CharField(max_length=10, unique=True)
    nom_matiere = models.CharField(max_length=100)
    specialite = models.ForeignKey(Specialite, on_delete=models.PROTECT, db_column='id_specialite')

    class Meta:
        db_table = 'matiere'
        managed = False

# --------------------------
# Table: emploi_temps
# --------------------------
class EmploiTemps(models.Model):
    id_emploi = models.IntegerField(primary_key=True)
    jour = models.CharField(max_length=10)
    heure_debut = models.CharField(max_length=5)
    heure_fin = models.CharField(max_length=5)
    matiere = models.ForeignKey(Matiere, on_delete=models.PROTECT, db_column='id_matiere')
    groupe = models.ForeignKey(Groupe, on_delete=models.PROTECT, db_column='id_groupe')

    class Meta:
        db_table = 'emploi_temps'
        managed = False

# --------------------------
# Table: seance
# --------------------------
class Seance(models.Model):
    id_seance = models.IntegerField(primary_key=True)
    date_seance = models.DateField()
    emploi = models.ForeignKey(EmploiTemps, on_delete=models.PROTECT, db_column='id_emploi')

    class Meta:
        db_table = 'seance'
        managed = False

# --------------------------
# Table: utilisateur
# --------------------------

class UtilisateurManager(BaseUserManager):
    def create_user(self, username, password=None, role='SURVEILLANT'):
        user = self.model(username=username, role=role)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, username, password=None):
        return self.create_user(username, password, role='ADMIN')

class Utilisateur(AbstractBaseUser):
    id_user = models.AutoField(primary_key=True)
    username = models.CharField(max_length=50, unique=True)
    role = models.CharField(max_length=20)
    
    objects = UtilisateurManager()
    
    USERNAME_FIELD = 'username'
    REQUIRED_FIELDS = []
    
    class Meta:
        db_table = 'utilisateur'
        managed = False  # لأن الجدول موجود مسبقًا في Oracle
    
    @property
    def is_staff(self):
        return self.role == 'ADMIN'
    
    def has_perm(self, perm, obj=None):
        return self.role == 'ADMIN'
    
    def has_module_perms(self, app_label):
        return self.role == 'ADMIN'
# --------------------------
# Table: presence
# --------------------------
class Presence(models.Model):
    id_presence = models.IntegerField(primary_key=True)
    etudiant = models.ForeignKey(Etudiant, on_delete=models.PROTECT, db_column='id_etudiant')
    seance = models.ForeignKey(Seance, on_delete=models.PROTECT, db_column='id_seance')
    statut = models.CharField(max_length=10)
    justification = models.CharField(max_length=255, blank=True, null=True)
    date_saisie = models.DateField(blank=True, null=True)
    utilisateur = models.ForeignKey(Utilisateur, on_delete=models.PROTECT, db_column='id_user')

    class Meta:
        db_table = 'presence'
        unique_together = (('etudiant', 'seance'),)
        managed = False

# --------------------------
# Table: historique_operation
# --------------------------
class HistoriqueOperation(models.Model):
    id_operation = models.IntegerField(primary_key=True)
    type_operation = models.CharField(max_length=30)
    date_operation = models.DateField(blank=True, null=True)
    description = models.CharField(max_length=255, blank=True, null=True)
    utilisateur = models.ForeignKey(Utilisateur, on_delete=models.PROTECT, db_column='id_user')

    class Meta:
        db_table = 'historique_operation'
        managed = False

# --------------------------
# Table: notification
# --------------------------
class Notification(models.Model):
    id_notification = models.IntegerField(primary_key=True)
    etudiant = models.ForeignKey(Etudiant, on_delete=models.PROTECT, db_column='id_etudiant')
    message = models.CharField(max_length=255)
    date_envoi = models.DateField(blank=True, null=True)
    statut = models.CharField(max_length=20, blank=True, null=True)

    class Meta:
        db_table = 'notification'
        managed = False

