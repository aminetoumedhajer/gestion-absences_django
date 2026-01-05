from django.shortcuts import render, redirect
from django.db import connection, DatabaseError
# from django.contrib.auth.decorators import login_required
import oracledb as cx_Oracle
from datetime import datetime, date
from django.http import HttpResponse
from django.db import connection
from datetime import date, datetime


# ==================== LOGIN / LOGOUT ====================
def login_view(request):
    """
    Vue de connexion - 100% PL/SQL
    Django est utilisé uniquement pour:
    - Recevoir les données du formulaire
    - Appeler la fonction PL/SQL FN_LOGIN
    - Gérer la session utilisateur
    - Rediriger selon le rôle
    """
    error = None

    if request.method == "POST":
        username = request.POST.get("username")
        password = request.POST.get("password")

        try:
            with connection.cursor() as cursor:
                # ✅ Appel simple des fonctions PL/SQL (plus stable avec Django)
                role = cursor.callfunc("PKG_UTILISATEUR.FN_LOGIN", cx_Oracle.STRING, [username, password])
                user_id = cursor.callfunc("PKG_UTILISATEUR.FN_GET_USER_ID", cx_Oracle.NUMBER, [username, password])
                
                if role and user_id:
                    # ✅ Authentification réussie
                    request.session['username'] = username
                    request.session['role'] = role
                    request.session['user_id'] = int(user_id)
                    request.session['is_authenticated'] = True
                    
                    if role == 'ADMIN':
                        return redirect('admin_dashboard')
                    elif role == 'SURVEILLANT':
                        return redirect('surveillant_dashboard')
                    else:
                        error = "Rôle inconnu"
                else:
                    # ❌ Échec: username ou password incorrect
                    error = "Nom d'utilisateur ou mot de passe incorrect"
                    
        except DatabaseError as e:
            error = f"Erreur base de données: {e}"

    return render(request, 'login.html', {'error': error})


def logout_view(request):
    """
    Vue de déconnexion - Nettoie la session
    """
    # Effacer toutes les données de session
    request.session.flush()
    return redirect('login')


# ==================== ADMIN DASHBOARD ====================

def Dadmin_dashboard(request):
    cursor = connection.cursor()
    
    # 1. Fetch Global Stats (Cards)
    dashboard_stats = {
        "nb_etudiants": 0,
        "nb_present_jour": 0,
        "nb_abs_justifie": 0,
        "nb_abs_injustifie": 0
    }
    
    try:
        ref_cursor = cursor.callfunc("PKG_RAPPORT.FN_DASHBOARD_STATS", cx_Oracle.CURSOR)
        row = ref_cursor.fetchone() # Expecting one row
        if row:
            dashboard_stats = {
                "nb_etudiants": row[0],
                "nb_present_jour": row[1],
                "nb_abs_justifie": row[2],
                "nb_abs_injustifie": row[3]
            }
    except DatabaseError:
        pass

    # 2. Fetch Detailed Stats (Table) - Filterable
    # Filters
    f_spec = request.GET.get('spec')
    f_niv = request.GET.get('niv')
    f_grp = request.GET.get('grp')
    do_filter = request.GET.get('filter')

    # Dropdown data via PL/SQL
    try:
        all_specs = cursor.callfunc("PKG_REFERENTIEL.FN_GET_SPECIALITES", cx_Oracle.CURSOR).fetchall()
        all_nivs = cursor.callfunc("PKG_REFERENTIEL.FN_GET_NIVEAUX", cx_Oracle.CURSOR).fetchall()
        # Fetch groups based on selection to avoid duplicates
        p_spec = int(f_spec) if f_spec else None
        p_niv = int(f_niv) if f_niv else None
        all_grps = cursor.callfunc("PKG_REFERENTIEL.FN_GET_GROUPES", cx_Oracle.CURSOR, [p_spec, p_niv]).fetchall()
    except DatabaseError:
        all_specs, all_nivs, all_grps = [], [], []

    try:
        sql = """
            SELECT s.nom_specialite, n.libelle_niveau, g.code_groupe, 
                   (SELECT COUNT(*) FROM presence p 
                    JOIN etudiant e ON p.id_etudiant = e.id_etudiant 
                    WHERE e.id_groupe = g.id_groupe AND p.statut = 'PRESENT') as total_presents,
                   (SELECT COUNT(*) FROM presence p 
                    JOIN etudiant e ON p.id_etudiant = e.id_etudiant 
                    WHERE e.id_groupe = g.id_groupe AND p.statut = 'ABSENT') as total_absents
            FROM groupe g
            JOIN specialite s ON g.id_specialite = s.id_specialite
            JOIN niveau n ON g.id_niveau = n.id_niveau
            WHERE 1=1
        """
        native_cursor = cursor.cursor
        params = {}
        if f_spec:
            sql += " AND s.id_specialite = :spec"
            params['spec'] = f_spec
        if f_niv:
            sql += " AND n.id_niveau = :niv"
            params['niv'] = f_niv
        
        native_cursor.execute(sql, params)
        rows = native_cursor.fetchall()
        stats = [
            {"specialite": r[0], "niveau": r[1], "groupe": r[2], "presents": r[3], "absents": r[4]}
            for r in rows
        ]
    except DatabaseError:
        stats = []

    # 3. Student Stats (if Spec + Niv + Grp selected)
    student_stats = []
    if f_spec and f_niv and f_grp:
        try:
            sql_std = """
                SELECT e.matricule, e.nom_complet,
                       (SELECT COUNT(*) FROM presence p WHERE p.id_etudiant = e.id_etudiant AND p.statut = 'PRESENT') as nb_present,
                       (SELECT COUNT(*) FROM presence p WHERE p.id_etudiant = e.id_etudiant AND p.statut = 'ABSENT') as nb_absent
                FROM etudiant e
                JOIN groupe g ON e.id_groupe = g.id_groupe
                WHERE g.code_groupe = :grp
                  AND g.id_specialite = :spec
                  AND g.id_niveau = :niv
            """
            native_cursor.execute(sql_std, {'grp': f_grp, 'spec': f_spec, 'niv': f_niv})
            rows_std = native_cursor.fetchall()
            student_stats = [
                {"matricule": r[0], "nom": r[1], "presents": r[2], "absents": r[3]}
                for r in rows_std
            ]
        except DatabaseError:
            pass

    return render(request, "Dadmin/dashboard.html", {
        "dashboard_stats": dashboard_stats,
        "stats": stats,
        "all_specs": all_specs,
        "all_nivs": all_nivs,
        "all_grps": all_grps,
        "selected_spec": int(f_spec) if f_spec else None,
        "selected_niv": int(f_niv) if f_niv else None,
        "selected_grp": f_grp,
        "student_stats": student_stats,
    })



def Dadmin_etudiants(request):
    id_specialite = request.GET.get("specialite")
    id_niveau = request.GET.get("niveau")
    id_groupe = request.GET.get("groupe")

    cursor = connection.cursor()

    # Filters for Dropdowns via PL/SQL
    try:
        specialites = cursor.callfunc("PKG_REFERENTIEL.FN_GET_SPECIALITES", cx_Oracle.CURSOR).fetchall()
        niveaux = cursor.callfunc("PKG_REFERENTIEL.FN_GET_NIVEAUX", cx_Oracle.CURSOR).fetchall()
        
        p_spec = int(id_specialite) if id_specialite else None
        p_niv = int(id_niveau) if id_niveau else None
        groupes = cursor.callfunc("PKG_REFERENTIEL.FN_GET_GROUPES", cx_Oracle.CURSOR, [p_spec, p_niv]).fetchall()
        
        # Get all groups for the edit modal
        all_groupes = cursor.callfunc("PKG_REFERENTIEL.FN_GET_ALL_GROUPES_FULL", cx_Oracle.CURSOR).fetchall()
    except DatabaseError:
        specialites, niveaux, groupes, all_groupes = [], [], [], []
    
    # Search param
    search_matricule = request.GET.get("search_matricule")
    
    # Sticky form values for preservation during filtering
    sticky = {
        "nom": request.GET.get("nom", ""),
        "mat": request.GET.get("mat", ""),
        "nn": request.GET.get("nn", ""),
        "em": request.GET.get("em", "")
    }
    
    success_msg = request.GET.get("success")

    error_msg = None

    # ---------------- إضافة طالب (CALL SP) ----------------
    if request.method == "POST" and "add" in request.POST:
        matricule = request.POST["matricule"]
        numero_national = request.POST["numero_national"]
        nom = request.POST["nom"]
        email = request.POST["email"]
        id_groupe = request.POST["id_groupe"]
        
        # Récupération de l'ID utilisateur depuis la session
        current_user_id = request.session.get('user_id')
        
        if not current_user_id:
            return redirect('login')
        try:
            cursor.callproc("PKG_GESTION_ETUDIANTS.SP_AJOUTER", [
                matricule, numero_national, nom, email, id_groupe, current_user_id
            ])
            # Redirect with success flag
            return redirect("/Dadmin/etudiants/?success=1")
        except DatabaseError as e:
            error_msg = f"Erreur Oracle: {e}"

    # ---------------- حذف (CALL SP) ----------------
    if request.method == "POST" and "delete" in request.POST:
        id_etudiant = request.POST["id_etudiant"]
        current_user_id = request.session.get('user_id')
        
        try:
            cursor.callproc("PKG_GESTION_ETUDIANTS.SP_SUPPRIMER", [id_etudiant, current_user_id])
            return redirect("admin_etudiants")
        except DatabaseError as e:
            error_msg = f"Erreur Oracle: {e}"

    # ---------------- تعديل (CALL SP) ----------------
    if request.method == "POST" and "update" in request.POST:
        id_etudiant = request.POST["id_etudiant"]
        matricule = request.POST["matricule"]
        num_nat = request.POST["numero_national"]
        nom = request.POST["nom"]
        email = request.POST["email"]
        id_groupe = request.POST["id_groupe"]
        current_user_id = request.session.get('user_id')

        try:
            cursor.callproc("PKG_GESTION_ETUDIANTS.SP_MODIFIER", [
                id_etudiant, matricule, num_nat, nom, email, id_groupe, current_user_id
            ])
            return redirect("admin_etudiants")
        except DatabaseError as e:
            error_msg = f"Erreur Oracle: {e}"

    # Convert to int or keep as string for template comparison
    sel_spec = int(id_specialite) if id_specialite else None
    sel_niv = int(id_niveau) if id_niveau else None
    sel_grp = id_groupe # Can be ID or Code (string)

    return render(
        request,
        "Dadmin/etudiants.html",
        {
            "specialites": specialites,
            "niveaux": niveaux,
            "groupes": groupes,
            "all_groupes": all_groupes,
            "etudiants": get_students_list(id_specialite, id_niveau, id_groupe, search_matricule),
            "selected_specialite": sel_spec,
            "selected_niveau": sel_niv,
            "selected_groupe": sel_grp,
            "search_term": search_matricule if search_matricule else "",
            "error": error_msg,
            "success": success_msg,
            "sticky": sticky
        }
    )


def get_students_list(id_specialite=None, id_niveau=None, id_groupe=None, matricule=None):
    cursor = connection.cursor()
    native_cursor = cursor.cursor
    sql = "PKG_GESTION_ETUDIANTS.FN_LISTE_ETUDIANTS"
    try:
        p_spec = int(id_specialite) if id_specialite else None
        p_niveau = int(id_niveau) if id_niveau else None
        
        p_groupe_id = None
        p_groupe_code = None
        if id_groupe:
            if str(id_groupe).isdigit():
                p_groupe_id = int(id_groupe)
            else:
                p_groupe_code = id_groupe
                
        p_matricule = matricule if matricule else None
        
        # Call with 5 parameters (p_spec, p_niv, p_grp_id, p_search, p_grp_code)
        ref_cursor = native_cursor.callfunc(sql, cx_Oracle.CURSOR, [p_spec, p_niveau, p_groupe_id, p_matricule, p_groupe_code])
        return ref_cursor.fetchall()
    except DatabaseError:
        return []


def Dadmin_stats(request):
    # Placeholder for PKG_STATISTIQUES
    return render(request, "Dadmin/stats.html", {"presents": 0, "absents": 0})


def surveillant_dashboard(request):
    """
    Tableau de bord du surveillant - Logique PL/SQL
    """
    cursor = connection.cursor()
    
    # 1. إحصائيات اليوم (Stats du jour)
    stats = {
        'total_students': 0,
        'absences_today': 0,
        'justified_today': 0,
        'unjustified_today': 0
    }
    
    error_msg = None
    try:
        # ✅ Appel de la fonction qui retourne un curseur (Méthode stable utilisée dans l'Admin Dashboard)
        ref_cursor = cursor.callfunc("PKG_SURVEILLANT_DASHBOARD.FN_GET_DAILY_STATS", cx_Oracle.CURSOR)
        row = ref_cursor.fetchone()
        
        if row:
            stats = {
                'total_students': int(row[0] or 0),
                'absences_today': int(row[1] or 0),
                'justified_today': int(row[2] or 0),
                'unjustified_today': int(row[3] or 0)
            }
        
    except Exception as e:
        error_msg = f"Erreur lors de la récupération des statistiques: {e}"
        print(f"Error stats surveillant: {e}")

    # 2. الفلترة للجدول (Filtres pour l'emploi du temps)
    f_spec = request.GET.get('spec')
    f_niv = request.GET.get('niv')
    f_jour = request.GET.get('jour')
    
    # Dropdowns via REFERENTIEL
    try:
        specialites = cursor.callfunc("PKG_REFERENTIEL.FN_GET_SPECIALITES", cx_Oracle.CURSOR).fetchall()
        niveaux = cursor.callfunc("PKG_REFERENTIEL.FN_GET_NIVEAUX", cx_Oracle.CURSOR).fetchall()
    except DatabaseError:
        specialites, niveaux = [], []

    days_list = ["LUNDI", "MARDI", "MERCREDI", "JEUDI", "VENDREDI", "SAMEDI", "DIMANCHE"]

    # 3. جلب الجدول المصفى (Schedule filtré)
    filtered_schedule = []
    if f_spec and f_niv and f_jour:
        try:
            ref_cursor = cursor.callfunc("PKG_SURVEILLANT_DASHBOARD.FN_GET_FILTERED_SCHEDULE", cx_Oracle.CURSOR, [int(f_spec), int(f_niv), f_jour])
            rows = ref_cursor.fetchall()
            # columns: h_debut, h_fin, nom_matiere, code_groupe, salle
            filtered_schedule = [
                {'h_deb': r[0], 'h_fin': r[1], 'matiere': r[2], 'groupe': r[3], 'salle': r[4]}
                for r in rows
            ]
        except DatabaseError as e:
            print(f"Error schedule surveillant: {e}")

    return render(request, "surveillant/dashboard.html", {
        "stats": stats,
        "specialites": specialites,
        "niveaux": niveaux,
        "days_list": days_list,
        "selected_spec": int(f_spec) if f_spec else None,
        "selected_niv": int(f_niv) if f_niv else None,
        "selected_jour": f_jour,
        "filtered_schedule": filtered_schedule,
        "error_msg": error_msg,
    })


def surveillant_saisie(request):
    cursor = connection.cursor()
    f_spec = request.GET.get("spec")
    f_niv = request.GET.get("niv")
    f_grp = request.GET.get("grp")
    
    # Dropdowns via PL/SQL
    try:
        specialites = cursor.callfunc("PKG_REFERENTIEL.FN_GET_SPECIALITES", cx_Oracle.CURSOR).fetchall()
        niveaux = cursor.callfunc("PKG_REFERENTIEL.FN_GET_NIVEAUX", cx_Oracle.CURSOR).fetchall()
        
        p_spec = int(f_spec) if f_spec and f_spec.isdigit() else None
        p_niv = int(f_niv) if f_niv and f_niv.isdigit() else None
        groupes = cursor.callfunc("PKG_REFERENTIEL.FN_GET_GROUPES", cx_Oracle.CURSOR, [p_spec, p_niv]).fetchall()
    except DatabaseError:
        specialites, niveaux, groupes = [], [], []

    etudiants = []
    if f_grp and f_grp.isdigit():
        try:
            # Get attendance summary for today
            ref_cursor = cursor.callfunc("PKG_SURVEILLANT_SAISIE.FN_GET_ATTENDANCE_SUMMARY", 
                                       cx_Oracle.CURSOR, 
                                       [p_spec, p_niv, int(f_grp)])
            rows = ref_cursor.fetchall()
            
            # Process rows to split the overview string into a list of dicts
            for row in rows:
                overview_str = row[5] or ""
                sessions_raw = [s.strip() for s in overview_str.split("|") if s.strip()]
                sessions_structured = []
                
                # إزالة التكرار
                seen_sessions = set()
                for s in sessions_raw:
                    if s not in seen_sessions:
                        seen_sessions.add(s)
                        # Format: "Math (08:00-10:00): Present"
                        parts = s.split(": ")
                        status = parts[1] if len(parts) > 1 else "Non saisi"
                        sessions_structured.append({
                            'text': s,
                            'status': 'ABSENT' if 'Absent' in status else ('PRESENT' if 'Présent' in status or 'Present' in status else 'NONE')
                        })
                
                etudiants.append({
                    'id': row[0],
                    'matricule': row[1],
                    'nom': row[2],
                    'jour': row[3],
                    'date': row[4],
                    'sessions': sessions_structured
                })
        except DatabaseError as e:
            print(f"Error summary: {e}")

    return render(request, "surveillant/saisie.html", {
        "specialites": specialites, 
        "niveaux": niveaux, 
        "groupes": groupes,
        "etudiants": etudiants, 
        "selected_spec": f_spec,
        "selected_niv": f_niv, 
        "selected_grp": f_grp,
        "date_jour": "Aujourd'hui"
    })
def surveillant_saisie_detail(request):
    cursor = connection.cursor()
    f_spec = request.GET.get("spec", "")
    f_niv = request.GET.get("niv", "")
    f_grp = request.GET.get("grp", "")
    f_jour = request.GET.get("jour", "")
    
    # اليوم الحالي
    today_date = date.today()
    
    # جلب القوائم المنسدلة
    specialites = []
    niveaux = []
    groupes = []
    
    try:
        # 1. جلب التخصصات
        cursor.execute("SELECT id_specialite, nom_specialite FROM specialite ORDER BY nom_specialite")
        specialites = cursor.fetchall()
        
        # 2. جلب المستويات
        cursor.execute("SELECT id_niveau, libelle_niveau FROM niveau ORDER BY id_niveau")
        niveaux = cursor.fetchall()
        
        # 3. جلب المجموعات إذا كان هناك تخصص ومستوى
        if f_spec and f_niv:
            cursor.execute("""
                SELECT g.id_groupe, g.code_groupe, s.nom_specialite, n.libelle_niveau
                FROM groupe g
                JOIN specialite s ON g.id_specialite = s.id_specialite
                JOIN niveau n ON g.id_niveau = n.id_niveau
                WHERE g.id_specialite = %s AND g.id_niveau = %s
                ORDER BY g.code_groupe
            """, [int(f_spec), int(f_niv)])
            groupes = cursor.fetchall()
            
    except Exception as e:
        print(f"Error loading dropdowns: {e}")
        specialites, niveaux, groupes = [], [], []

    # أيام الأسبوع
    days_list = ["LUNDI", "MARDI", "MERCREDI", "JEUDI", "VENDREDI", "SAMEDI", "DIMANCHE"]
    
    etudiants = []
    message = None
    sessions_info = []
    
    # إذا كان هناك مجموعة ويوم محدد
    if f_grp and f_jour:
        try:
            group_id = int(f_grp)
            
            print(f"DEBUG: Group ID: {group_id}, Day: {f_jour}")
            
            # 1. جلب المواد من emploi_temps
            cursor.execute("""
                SELECT 
                    et.id_emploi,
                    m.nom_matiere,
                    et.heure_debut,
                    et.heure_fin,
                    et.salle,
                    et.enseignant,
                    m.code_matiere
                FROM emploi_temps et
                JOIN matiere m ON et.id_matiere = m.id_matiere
                WHERE et.id_groupe = %s 
                  AND UPPER(et.jour) = UPPER(%s)
                ORDER BY et.heure_debut
            """, [group_id, f_jour])
            
            sessions_direct = cursor.fetchall()
            print(f"DEBUG: Direct query found {len(sessions_direct)} sessions")
            
            if not sessions_direct:
                message = f"⚠️ Aucun emploi du temps trouvé pour ce groupe le {f_jour}"
                print("DEBUG: No sessions found in emploi_temps")
            else:
                # عرض المواد التي تم العثور عليها
                for sess in sessions_direct:
                    sessions_info.append({
                        'id_emploi': sess[0],
                        'matiere': sess[1],
                        'h_debut': sess[2],
                        'h_fin': sess[3],
                        'salle': sess[4],
                        'enseignant': sess[5],
                        'code': sess[6]
                    })
                    print(f"  - ID:{sess[0]} - {sess[1]} ({sess[2]} - {sess[3]})")
            
            # 2. جلب الطلاب في المجموعة
            cursor.execute("""
                SELECT id_etudiant, matricule, nom_complet, email
                FROM etudiant
                WHERE id_groupe = %s
                ORDER BY nom_complet
            """, [group_id])
            
            students = cursor.fetchall()
            print(f"DEBUG: Found {len(students)} students")
            
            # 3. توليد seances إذا لم تكن موجودة
            try:
                cursor.callproc('SP_ENSURE_SEANCES', [group_id, today_date])
                print("DEBUG: SP_ENSURE_SEANCES executed")
            except Exception as e:
                print(f"DEBUG: Error in SP_ENSURE_SEANCES: {e}")
            
            # 4. جلب حالة الحضور الحالية
            status_map = {}
            if sessions_direct:
                try:
                    # جلب حالات الحضور
                    cursor.execute("""
                        SELECT p.id_etudiant, p.id_seance, p.statut
                        FROM presence p
                        JOIN seance s ON p.id_seance = s.id_seance
                        JOIN emploi_temps et ON s.id_emploi = et.id_emploi
                        WHERE et.id_groupe = %s 
                          AND UPPER(et.jour) = UPPER(%s)
                          AND TRUNC(s.date_seance) = TRUNC(%s)
                    """, [group_id, f_jour, today_date])
                    
                    for row in cursor.fetchall():
                        student_id, seance_id, status = row
                        if student_id not in status_map:
                            status_map[student_id] = {}
                        status_map[student_id][seance_id] = status
                    
                    print(f"DEBUG: Found {len(status_map)} students with existing status")
                        
                except Exception as e:
                    print(f"DEBUG: Error getting statuses: {e}")
            
            # 5. بناء قائمة الطلاب مع المواد
            etudiants_list = []
            for student in students:
                student_id, matricule, nom_complet, email = student
                
                student_sessions = []
                for sess in sessions_direct:
                    id_emploi = sess[0]
                    matiere = sess[1]
                    h_debut = sess[2]
                    h_fin = sess[3]
                    salle = sess[4]
                    enseignant = sess[5]
                    code_matiere = sess[6]
                    
                    # الحصول على id_seance المقابل
                    seance_id = 0
                    cursor.execute("""
                        SELECT id_seance FROM seance 
                        WHERE id_emploi = %s AND TRUNC(date_seance) = TRUNC(%s)
                    """, [id_emploi, today_date])
                    
                    seance_result = cursor.fetchone()
                    if seance_result:
                        seance_id = seance_result[0]
                    
                    # الحصول على الحالة
                    current_status = None
                    if seance_id > 0 and student_id in status_map:
                        current_status = status_map[student_id].get(seance_id)
                    
                    # إنشاء معرف فريد للمادة
                    session_key = f"{id_emploi}_{code_matiere}"
                    
                    student_sessions.append({
                        'emploi_id': id_emploi,
                        'seance_id': seance_id,
                        'matiere': matiere,
                        'h_deb': h_debut,
                        'h_fin': h_fin,
                        'salle': salle,
                        'enseignant': enseignant,
                        'code_matiere': code_matiere,
                        'session_key': session_key,
                        'status': current_status
                    })
                
                etudiants_list.append({
                    'id': student_id,
                    'matricule': matricule,
                    'nom': nom_complet,
                    'email': email,
                    'sessions': student_sessions
                })
            
            etudiants = etudiants_list
            print(f"DEBUG: Built {len(etudiants)} students with {sum(len(e['sessions']) for e in etudiants)} sessions total")
            
        except Exception as e:
            message = f"Erreur: {str(e)}"
            print(f"DEBUG: Exception: {e}")
            import traceback
            traceback.print_exc()

    # معالجة حفظ البيانات (POST)
    if request.method == "POST":
        current_user_id = request.session.get('user_id')
        if not current_user_id:
            message = "Erreur: Utilisateur non authentifié"
        else:
            try:
                if f_grp and f_jour:
                    # جمع البيانات من النموذج
                    post_data = {}
                    for key, value in request.POST.items():
                        if key.startswith('statut_'):
                            post_data[key] = value
                    
                    print(f"DEBUG: POST data keys: {list(post_data.keys())}")
                    
                    # معالجة كل طالب
                    for e in etudiants:
                        e_id = e['id']
                        bulk_data = []
                        
                        for s in e['sessions']:
                            # المفتاح الأصلي: statut_etudiantId_emploiId
                            statut_key = f"statut_{e_id}_{s['emploi_id']}"
                            statut = post_data.get(statut_key)
                            
                            print(f"DEBUG: Looking for key {statut_key}, found: {statut}")
                            
                            if statut and statut in ['PRESENT', 'ABSENT']:
                                bulk_data.append(f"{s['emploi_id']}:{statut}")
                        
                        if bulk_data:
                            data_str = "|".join(bulk_data)
                            print(f"DEBUG: Saving for student {e_id}: {data_str}")
                            
                            # استخدام الإجراء لحفظ البيانات
                            cursor.callproc("PKG_SURVEILLANT_SAISIE.SP_SAVE_PRESENCE_BULK", 
                                          [e_id, data_str, current_user_id, today_date])
                    
                    message = "✅ Enregistrement effectué avec succès !"
                    # إعادة تحميل الصفحة لعرض البيانات المحدثة
                    return redirect(f"{request.path}?spec={f_spec}&niv={f_niv}&grp={f_grp}&jour={f_jour}&msg=success")
                    
            except Exception as e:
                message = f"❌ Erreur lors de l'enregistrement: {str(e)}"
                print(f"DEBUG: Error saving: {e}")
                import traceback
                traceback.print_exc()

    # إذا كان هناك رسالة نجاح في URL
    if request.GET.get('msg') == 'success':
        message = "✅ Enregistrement effectué avec succès !"

    context = {
        "specialites": specialites,
        "niveaux": niveaux,
        "groupes": groupes,
        "days_list": days_list,
        "etudiants": etudiants,
        "sessions_info": sessions_info,
        "selected_spec": f_spec,
        "selected_niv": f_niv,
        "selected_grp": f_grp,
        "selected_jour": f_jour,
        "message": message,
        "date_aujourdhui": today_date.strftime("%d/%m/%Y"),
        "debug_info": {
            "num_students": len(etudiants),
            "num_sessions": len(sessions_info),
            "total_student_sessions": sum(len(e['sessions']) for e in etudiants) if etudiants else 0,
            "group_id": f_grp,
            "day": f_jour
        }
    }
    
    return render(request, "surveillant/saisie_detail.html", context)
    

def TO_CHAR_DAY(d):
    # Helper to get French day name matching DB
    days = {0: 'LUNDI', 1: 'MARDI', 2: 'MERCREDI', 3: 'JEUDI', 4: 'VENDREDI', 5: 'SAMEDI', 6: 'DIMANCHE'}
    return days[d.weekday()]  


def surveillant_rapports(request):
    cursor = connection.cursor()
    
    # استلام جميع المعاملات من الطلب
    f_spec = request.GET.get("spec")
    f_niv = request.GET.get("niv")
    f_grp = request.GET.get("grp")
    f_statut = request.GET.get("statut")  # إضافة معامل statut
    f_date_debut = request.GET.get("date_debut")
    f_date_fin = request.GET.get("date_fin")
    
    # تحويل القيم إلى الأنواع المناسبة لـ PL/SQL
    p_spec = int(f_spec) if f_spec and f_spec.isdigit() else None
    p_niv = int(f_niv) if f_niv and f_niv.isdigit() else None
    p_grp = f_grp if f_grp else None
    p_statut = f_statut if f_statut else None
    
    # معالجة التواريخ
    try:
        p_date_debut = datetime.strptime(f_date_debut, '%Y-%m-%d').date() if f_date_debut else None
        p_date_fin = datetime.strptime(f_date_fin, '%Y-%m-%d').date() if f_date_fin else None
    except (ValueError, TypeError):
        p_date_debut = None
        p_date_fin = None
    
    try:
        # 1. الحصول على القوائم المنسدلة من PL/SQL
        all_specs = cursor.callfunc("PKG_REFERENTIEL.FN_GET_SPECIALITES", 
                                   cx_Oracle.CURSOR).fetchall()
        all_nivs = cursor.callfunc("PKG_REFERENTIEL.FN_GET_NIVEAUX", 
                                  cx_Oracle.CURSOR).fetchall()
        
        # الحصول على المجموعات مع التصفية
        all_grps = cursor.callfunc("PKG_RAPPORT_SURVEILLANT.FN_GET_GROUPES_REPORT", 
                                   cx_Oracle.CURSOR, 
                                   [p_spec, p_niv]).fetchall()
        
        # 2. الحصول على بيانات التقرير مع جميع الفلاتر
        ref_cursor = cursor.callfunc("PKG_RAPPORT_SURVEILLANT.FN_GET_RAPPORTS", 
                                    cx_Oracle.CURSOR,
                                    [p_spec, p_niv, p_grp, p_statut, p_date_debut, p_date_fin])
        
        rows = ref_cursor.fetchall()
        
        # معالجة البيانات لعرضها في القالب
        rapports = []
        for r in rows:
            rapports.append({
                "matricule": r[0], 
                "nom_complet": r[1], 
                "nom_matiere": r[2], 
                "date_seance": r[3],
                "heure_debut": r[4], 
                "heure_fin": r[5], 
                "statut": r[6], 
                "justification": r[7],
                "code_groupe": r[8],
                "nom_specialite": r[9],
                "libelle_niveau": r[10]
            })
        
    except Exception as e:
        print(f"Erreur lors de l'appel PL/SQL: {e}")
        all_specs, all_nivs, all_grps = [], [], []
        rapports = []
    
    return render(request, "surveillant/rapports.html", {
        "all_specs": all_specs, 
        "all_nivs": all_nivs, 
        "all_grps": all_grps,
        "rapports": rapports,
        "selected_spec": f_spec, 
        "selected_niv": f_niv,
        "selected_grp": f_grp,
        "selected_statut": f_statut,  # إضافة
        "selected_date_debut": f_date_debut,
        "selected_date_fin": f_date_fin
    })

def Dadmin_emploi(request):
    cursor = connection.cursor()
    
    id_specialite = request.GET.get("specialite")
    id_niveau = request.GET.get("niveau")
    id_groupe = request.GET.get("groupe")
    
    groupe_nom = ""
    try:
        specialites = cursor.callfunc("PKG_REFERENTIEL.FN_GET_SPECIALITES", cx_Oracle.CURSOR).fetchall()
        niveaux = cursor.callfunc("PKG_REFERENTIEL.FN_GET_NIVEAUX", cx_Oracle.CURSOR).fetchall()
        
        p_spec = int(id_specialite) if id_specialite else None
        p_niv = int(id_niveau) if id_niveau else None
        groupes = cursor.callfunc("PKG_REFERENTIEL.FN_GET_GROUPES", cx_Oracle.CURSOR, [p_spec, p_niv]).fetchall()
        
        emploi = []
        real_group_id = None
        
        if id_groupe:
            # First, check if it's a numeric ID
            if str(id_groupe).isdigit():
                real_group_id = int(id_groupe)
            else:
                # If not digits, it's likely a code_groupe
                native_cursor = cursor.cursor
                native_cursor.execute("SELECT MIN(id_groupe) FROM groupe WHERE code_groupe = :code", {'code': id_groupe})
                res_id = native_cursor.fetchone()
                if res_id and res_id[0]:
                    real_group_id = res_id[0]
            
            if real_group_id:
                # Get group name for display
                native_cursor = cursor.cursor
                native_cursor.execute("SELECT code_groupe FROM groupe WHERE id_groupe = :id", {'id': real_group_id})
                res_g = native_cursor.fetchone()
                if res_g: 
                    groupe_nom = res_g[0]

                rows = cursor.callfunc("PKG_GESTION_EMPLOI.FN_GET_EMPLOI_GROUPE", cx_Oracle.CURSOR, [real_group_id]).fetchall()
                
                # Pre-process sessions
                for r in rows:
                    try:
                        # Ensure we have hour as int for grid matching
                        h_int = int(str(r[2]).split(':')[0])
                        emploi.append(list(r) + [h_int])
                    except (ValueError, IndexError):
                        emploi.append(list(r) + [None])
            
    except DatabaseError:
        specialites, niveaux, groupes, emploi = [], [], [], []

    # Build a robust grid matrix for the template: grid[slot_index][day_index] = [sessions]
    days_list = ["LUNDI", "MARDI", "MERCREDI", "JEUDI", "VENDREDI", "SAMEDI", "DIMANCHE"]
    # We define slots as start and end hours
    slots = [
        (8, 10, "08h-10h"),
        (10, 12, "10h-12h"),
        (12, 14, "12h-14h"),
        (14, 15, "14h-15h"),
        (15, 17, "15h-17h"),
        (17, 19, "17h-19h")
    ]
    
    # Initialize empty grid
    grid = []
    for s_start, s_end, s_label in slots:
        row_cells = []
        for d in days_list:
            # Filter sessions matching this day and slot
            cell_sessions = []
            for item in emploi:
                try:
                    item_day = str(item[1]).upper().strip()
                    h_start = int(str(item[2]).split(':')[0])
                    h_end = int(str(item[3]).split(':')[0])
                    
                    # Match if the session starts at the slot's start hour
                    if item_day == d and h_start == s_start:
                        cell_sessions.append(item)
                except (ValueError, IndexError, AttributeError):
                    continue
            row_cells.append(cell_sessions)
        grid.append({'hour': s_label, 'cells': row_cells})

    return render(request, "Dadmin/emploi.html", {
        "specialites": specialites,
        "niveaux": niveaux,
        "groupes": groupes,
        "grid": grid,
        "groupe_nom": groupe_nom,
        "selected_spec": int(id_specialite) if id_specialite else None,
        "selected_niv": int(id_niveau) if id_niveau else None,
        "selected_grp": id_groupe,
        "emploi_count": len(emploi),
        "days_names": ["LUNDI", "MARDI", "MERCREDI", "JEUDI", "VENDREDI", "SAMEDI", "DIMANCHE"]
    })

def Dadmin_emploi_gestion(request):
    cursor = connection.cursor()
    
    id_specialite = request.GET.get("specialite")
    id_niveau = request.GET.get("niveau")
    id_groupe = request.GET.get("groupe")
    
    error_msg = None
    success_msg = None
    
    # --- حفظ حصة (إضافة أو تعديل) ---
    if request.method == "POST" and "save_heure" in request.POST:
        id_mod = request.POST.get("id_emploi_mod")
        jour = request.POST["jour"]
        h_deb = request.POST["h_deb"]
        h_fin = request.POST["h_fin"]
        mat_id = request.POST["matiere_id"]
        grp_id = request.POST["groupe_id"]
        salle = request.POST.get("salle", "")
        enseignant = request.POST.get("enseignant", "")
        
        try:
            if id_mod: # Edit
                cursor.callproc("PKG_GESTION_EMPLOI.SP_MODIFIER_HEURE", [id_mod, jour, h_deb, h_fin, mat_id, grp_id, salle, enseignant])
                success_msg = "Séance modifiée avec succès."
            else: # Add
                cursor.callproc("PKG_GESTION_EMPLOI.SP_AJOUTER_HEURE", [jour, h_deb, h_fin, mat_id, grp_id, salle, enseignant])
                success_msg = "Séance ajoutée avec succès."
        except DatabaseError as e:
            error_msg = f"Erreur: {e}"

    # --- حذف حصة ---
    if request.method == "POST" and "delete_heure" in request.POST:
        id_emp = request.POST["id_emploi"]
        try:
            cursor.callproc("PKG_GESTION_EMPLOI.SP_SUPPRIMER_HEURE", [id_emp])
            success_msg = "Séance supprimée."
        except DatabaseError as e:
            error_msg = f"Erreur: {e}"

    # --- جلب البيانات ---
    groupe_nom = ""
    try:
        specialites = cursor.callfunc("PKG_REFERENTIEL.FN_GET_SPECIALITES", cx_Oracle.CURSOR).fetchall()
        niveaux = cursor.callfunc("PKG_REFERENTIEL.FN_GET_NIVEAUX", cx_Oracle.CURSOR).fetchall()
        
        p_spec = int(id_specialite) if id_specialite else None
        p_niv = int(id_niveau) if id_niveau else None
        groupes = cursor.callfunc("PKG_REFERENTIEL.FN_GET_GROUPES", cx_Oracle.CURSOR, [p_spec, p_niv]).fetchall()
        
        matieres = []
        emploi = []
        real_group_id = None
        
        if id_groupe:
            if str(id_groupe).isdigit():
                real_group_id = int(id_groupe)
            else:
                native_cursor = cursor.cursor
                native_cursor.execute("SELECT MIN(id_groupe) FROM groupe WHERE code_groupe = :code", {'code': id_groupe})
                res_id = native_cursor.fetchone()
                if res_id and res_id[0]:
                    real_group_id = res_id[0]
            
            if real_group_id:
                # Get group name
                native_cursor = cursor.cursor
                native_cursor.execute("SELECT code_groupe FROM groupe WHERE id_groupe = :id", {'id': real_group_id})
                res_g = native_cursor.fetchone()
                if res_g: groupe_nom = res_g[0]

                if p_spec and p_niv:
                    matieres = cursor.callfunc("PKG_GESTION_EMPLOI.FN_GET_MATIERES", cx_Oracle.CURSOR, [p_spec, p_niv]).fetchall()
                
                rows = cursor.callfunc("PKG_GESTION_EMPLOI.FN_GET_EMPLOI_GROUPE", cx_Oracle.CURSOR, [real_group_id]).fetchall()
                emploi = []
                for r in rows:
                    try:
                        h_int = int(str(r[2]).split(':')[0])
                        emploi.append(list(r) + [h_int])
                    except (ValueError, IndexError):
                        emploi.append(list(r) + [None])
            
    except DatabaseError:
        specialites, niveaux, groupes, matieres, emploi = [], [], [], [], []

    return render(request, "Dadmin/emploi_gestion.html", {
        "specialites": specialites,
        "niveaux": niveaux,
        "groupes": groupes,
        "matieres": matieres,
        "emploi": emploi,
        "groupe_nom": groupe_nom,
        "selected_spec": int(id_specialite) if id_specialite else None,
        "selected_niv": int(id_niveau) if id_niveau else None,
        "selected_grp": id_groupe,
        "error": error_msg,
        "success": success_msg
    })

def Dadmin_presences(request):
    cursor = connection.cursor()
    
    # التاريخ الافتراضي: آخر تاريخ فيه حضور
    default_date = date.today()
    f_date = request.GET.get("date", default_date.strftime('%Y-%m-%d'))
    f_spec = request.GET.get("spec", "")
    f_niv = request.GET.get("niv", "")
    f_grp = request.GET.get("grp", "")
    
    # القوائم المنسدلة
    try:
        cursor.execute("SELECT id_specialite, nom_specialite FROM specialite ORDER BY nom_specialite")
        specialites = cursor.fetchall()
        
        cursor.execute("SELECT id_niveau, libelle_niveau FROM niveau ORDER BY id_niveau")
        niveaux = cursor.fetchall()
        
        # جلب مجموعات من وجود حضور
        cursor.execute("""
            SELECT DISTINCT g.code_groupe, g.id_groupe 
            FROM groupe g
            JOIN etudiant e ON g.id_groupe = e.id_groupe
            JOIN presence p ON e.id_etudiant = p.id_etudiant
            WHERE p.statut = 'PRESENT'
            ORDER BY g.code_groupe
        """)
        groupes = cursor.fetchall()
        
    except Exception as e:
        specialites, niveaux, groupes = [], [], []
    
    # التاريخ
    selected_date = date.today()
    if f_date:
        try:
            selected_date = datetime.strptime(f_date, '%Y-%m-%d').date()
        except:
            selected_date = date.today()
    
    # جلب التواريخ التي فيها حضور
    dates_with_presence = []
    try:
        cursor.execute("""
            SELECT DISTINCT TRUNC(date_seance) as pres_date
            FROM seance s
            JOIN presence p ON s.id_seance = p.id_seance
            WHERE p.statut = 'PRESENT'
            ORDER BY pres_date DESC
            FETCH FIRST 10 ROWS ONLY
        """)
        dates_with_presence = [row[0] for row in cursor.fetchall()]
    except:
        dates_with_presence = []
    
    # اليوم الفرنسي
    jour_fr = ""
    try:
        cursor.execute("""
            SELECT TO_CHAR(TO_DATE(:date, 'YYYY-MM-DD'), 'DAY', 'NLS_DATE_LANGUAGE=FRENCH') 
            FROM DUAL
        """, {'date': selected_date.strftime('%Y-%m-%d')})
        result = cursor.fetchone()
        if result:
            jour_fr = result[0].strip()
    except:
        jour_fr = ""
    
    # جلب الحضور
    etudiants_presents = []
    total_presents = 0
    
    try:
        spec_id = int(f_spec) if f_spec and f_spec.isdigit() else None
        niv_id = int(f_niv) if f_niv and f_niv.isdigit() else None
        grp_id = int(f_grp) if f_grp and f_grp.isdigit() else None
        
        # تحويل التاريخ ليوم PL/SQL
        ref_cursor = cursor.callfunc("PKG_ADMIN_REPORTS.FN_GET_TODAY_PRESENCES", 
                                    cx_Oracle.CURSOR,
                                    [selected_date, spec_id, niv_id, grp_id])
        
        rows = ref_cursor.fetchall()
        
        for r in rows:
            matieres_info = r[6] if r[6] else ""
            matieres_list = []
            
            if matieres_info and matieres_info.lower() != "aucune matière":
                # تقسيم المواد
                if '|' in matieres_info:
                    matieres_parts = [m.strip() for m in matieres_info.split('|') if m.strip()]
                else:
                    matieres_parts = [matieres_info.strip()]
                
                for part in matieres_parts:
                    nom_matiere = part
                    temps = ""
                    jour = ""
                    
                    # استخراج الوقت
                    if '(' in part and ')' in part:
                        start_idx = part.find('(')
                        end_idx = part.find(')')
                        temps = part[start_idx+1:end_idx]
                        nom_matiere = part[:start_idx].strip()
                    
                    # استخراج اليوم
                    if ' - ' in part:
                        parts = part.split(' - ')
                        if len(parts) >= 2:
                            jour = parts[-1].strip()
                    
                    matieres_list.append({
                        'nom': nom_matiere,
                        'temps': temps,
                        'jour': jour
                    })
            
            etudiants_presents.append({
                "id": r[0],
                "matricule": r[1],
                "nom_complet": r[2],
                "specialite": r[3],
                "niveau": r[4],
                "groupe": r[5],
                "matieres_list": matieres_list,
                "has_matieres": len(matieres_list) > 0
            })
        
        total_presents = len(etudiants_presents)
        
    except Exception as e:
        etudiants_presents = []
    
    return render(request, "Dadmin/presences.html", {
        "etudiants_presents": etudiants_presents,
        "specialites": specialites,
        "niveaux": niveaux,
        "groupes": groupes,
        "selected_date": selected_date.strftime('%Y-%m-%d'),
        "selected_spec": f_spec,
        "selected_niv": f_niv,
        "selected_grp": f_grp,
        "jour_fr": jour_fr,
        "total_presents": total_presents,
        "today": date.today().strftime('%Y-%m-%d'),
        "dates_with_presence": dates_with_presence
    })




# views.py - كود كامل للدالة Dadmin_absences فقط
def Dadmin_absences(request):
    """
    عرض صفحة الغيابات مع الفلترة - النسخة النهائية
    """
    from django.db import connection
    import cx_Oracle
    from datetime import date, datetime
    from django.shortcuts import render
    
    # قيم افتراضية أولية
    specialites = []
    niveaux = []
    groupes = []
    etudiants_absents = []
    total_absents = 0
    total_justifies = 0
    total_non_justifies = 0
    jour_fr = ""
    dates_with_absences = []
    
    # الفلاتر من request GET
    f_date = request.GET.get("date", date.today().strftime('%Y-%m-%d'))
    f_spec = request.GET.get("spec", "")
    f_niv = request.GET.get("niv", "")
    f_grp = request.GET.get("grp", "")
    f_justifie = request.GET.get("justifie", "")
    
    # التاريخ المختار
    selected_date = date.today()
    if f_date:
        try:
            selected_date = datetime.strptime(f_date, '%Y-%m-%d').date()
        except:
            selected_date = date.today()
    
    cursor = None
    try:
        cursor = connection.cursor()
        
        print(f"DEBUG - Filters received:")
        print(f"  Date: {f_date}")
        print(f"  Spec: {f_spec}")
        print(f"  Niv: {f_niv}")
        print(f"  Grp: {f_grp}")
        print(f"  Justifie: {f_justifie}")
        
        # 1. جلب القوائم المنسدلة
        try:
            # التخصصات
            cursor.execute("SELECT id_specialite, nom_specialite FROM specialite ORDER BY nom_specialite")
            specialites = cursor.fetchall()
            print(f"DEBUG - Specialites loaded: {len(specialites)}")
            
            # المستويات
            cursor.execute("SELECT id_niveau, libelle_niveau FROM niveau ORDER BY id_niveau")
            niveaux = cursor.fetchall()
            print(f"DEBUG - Niveaux loaded: {len(niveaux)}")
            
        except Exception as e:
            print(f"ERROR loading specialites/niveaux: {e}")
        
        # 2. جلب المجموعات حسب التخصص والمستوى
        try:
            spec_id = int(f_spec) if f_spec and f_spec.isdigit() else None
            niv_id = int(f_niv) if f_niv and f_niv.isdigit() else None
            
            if spec_id is not None and niv_id is not None:
                # جلب المجموعات المحددة فقط
                cursor.execute("""
                    SELECT g.id_groupe, g.code_groupe, s.nom_specialite, n.libelle_niveau
                    FROM groupe g
                    JOIN specialite s ON g.id_specialite = s.id_specialite
                    JOIN niveau n ON g.id_niveau = n.id_niveau
                    WHERE g.id_specialite = :spec_id 
                      AND g.id_niveau = :niv_id
                    ORDER BY g.code_groupe
                """, {'spec_id': spec_id, 'niv_id': niv_id})
                groupes = cursor.fetchall()
                print(f"DEBUG - Groupes filtered: {len(groupes)} groups for spec={spec_id}, niv={niv_id}")
            else:
                # جلب كل المجموعات
                cursor.execute("""
                    SELECT DISTINCT g.id_groupe, g.code_groupe, s.nom_specialite, n.libelle_niveau
                    FROM groupe g
                    JOIN specialite s ON g.id_specialite = s.id_specialite
                    JOIN niveau n ON g.id_niveau = n.id_niveau
                    ORDER BY s.nom_specialite, n.libelle_niveau, g.code_groupe
                """)
                groupes = cursor.fetchall()
                print(f"DEBUG - All groupes: {len(groupes)} groups")
                
        except Exception as e:
            print(f"ERROR loading groupes: {e}")
        
        # 3. جلب التواريخ التي فيها غياب
        try:
            cursor.execute("""
                SELECT DISTINCT TRUNC(date_seance) as abs_date
                FROM seance s
                JOIN presence p ON s.id_seance = p.id_seance
                WHERE p.statut = 'ABSENT'
                ORDER BY abs_date DESC
                FETCH FIRST 10 ROWS ONLY
            """)
            dates_with_absences = [row[0] for row in cursor.fetchall()]
            print(f"DEBUG - Dates with absences: {len(dates_with_absences)}")
        except Exception as e:
            print(f"ERROR loading dates: {e}")
        
        # 4. اليوم الفرنسي
        try:
            cursor.execute("""
                SELECT TO_CHAR(TO_DATE(:date, 'YYYY-MM-DD'), 'DAY', 'NLS_DATE_LANGUAGE=FRENCH') 
                FROM DUAL
            """, {'date': selected_date.strftime('%Y-%m-%d')})
            result = cursor.fetchone()
            if result:
                jour_fr = result[0].strip()
            print(f"DEBUG - French day: {jour_fr}")
        except Exception as e:
            print(f"ERROR getting French day: {e}")
        
        # 5. جلب بيانات الغياب من Oracle
        try:
            # تحويل الفلاتر
            spec_id = int(f_spec) if f_spec and f_spec.isdigit() else None
            niv_id = int(f_niv) if f_niv and f_niv.isdigit() else None
            grp_id = int(f_grp) if f_grp and f_grp.isdigit() else None
            
            # معالجة حالة التبرير
            justifie_param = None
            if f_justifie == 'O':
                justifie_param = 'O'
            elif f_justifie == 'N':
                justifie_param = 'N'
            
            print(f"DEBUG - Calling Oracle function FN_GET_TODAY_ABSENCES with:")
            print(f"  Date: {selected_date}")
            print(f"  Spec ID: {spec_id}")
            print(f"  Niv ID: {niv_id}")
            print(f"  Grp ID: {grp_id}")
            print(f"  Justifie param: {justifie_param}")
            
            # استدعاء دالة Oracle
            ref_cursor = cursor.callfunc(
                "PKG_ADMIN_REPORTS.FN_GET_TODAY_ABSENCES", 
                cx_Oracle.CURSOR,
                [selected_date, spec_id, niv_id, grp_id, justifie_param]
            )
            
            print("DEBUG - Oracle function call successful!")
            
            # جلب النتائج
            rows = ref_cursor.fetchall()
            print(f"DEBUG - Rows from Oracle: {len(rows)}")
            
            for r in rows:
                matieres_info = r[6] if r[6] else "Aucune matière"
                matieres_list = []
                
                if matieres_info and matieres_info.lower() != "aucune matière":
                    if '|' in matieres_info:
                        matieres_parts = [m.strip() for m in matieres_info.split('|') if m.strip()]
                    else:
                        matieres_parts = [matieres_info.strip()]
                    
                    for part in matieres_parts:
                        nom_matiere = part
                        temps = ""
                        jour = ""
                        
                        if '(' in part and ')' in part:
                            start_idx = part.find('(')
                            end_idx = part.find(')')
                            temps = part[start_idx+1:end_idx]
                            nom_matiere = part[:start_idx].strip()
                        
                        if ' - ' in part:
                            parts = part.split(' - ')
                            if len(parts) >= 2:
                                jour = parts[-1].strip()
                        
                        matieres_list.append({
                            'nom': nom_matiere,
                            'temps': temps,
                            'jour': jour
                        })
                
                justification = r[7] if r[7] else ""
                justifie = r[8] if r[8] else "N"
                presence_id = r[9] if r[9] else None
                
                etudiants_absents.append({
                    "id": r[0],
                    "matricule": r[1],
                    "nom_complet": r[2],
                    "specialite": r[3],
                    "niveau": r[4],
                    "groupe": r[5],
                    "matieres_list": matieres_list,
                    "has_matieres": len(matieres_list) > 0,
                    "justification": justification,
                    "justifie": justifie,
                    "presence_id": presence_id
                })
            
            total_absents = len(etudiants_absents)
            total_justifies = sum(1 for e in etudiants_absents if e['justification'] and e['justification'].strip())
            total_non_justifies = total_absents - total_justifies
            
            print(f"DEBUG - Processing complete: {total_absents} students")
            print(f"DEBUG - Justified: {total_justifies}, Non-justified: {total_non_justifies}")
            
        except Exception as e:
            print(f"ERROR loading absences data: {e}")
            import traceback
            traceback.print_exc()
            
    except Exception as e:
        print(f"CRITICAL ERROR in Dadmin_absences: {e}")
        import traceback
        traceback.print_exc()
    finally:
        if cursor:
            cursor.close()
    
    # إرجاع البيانات إلى القالب
    context = {
        "etudiants_absents": etudiants_absents,
        "specialites": specialites,
        "niveaux": niveaux,
        "groupes": groupes,
        "selected_date": selected_date.strftime('%Y-%m-%d'),
        "selected_spec": f_spec,
        "selected_niv": f_niv,
        "selected_grp": f_grp,
        "selected_justifie": f_justifie,
        "jour_fr": jour_fr,
        "total_absents": total_absents,
        "total_justifies": total_justifies,
        "total_non_justifies": total_non_justifies,
        "today": date.today().strftime('%Y-%m-%d'),
        "dates_with_absences": dates_with_absences
    }
    
    print(f"DEBUG - Returning context with {total_absents} students")
    return render(request, "Dadmin/absences.html", context)


def modifier_justification(request):
    """
    تعديل تبرير الغياب
    """
    if request.method == "POST":
        try:
            from django.db import connection
            cursor = connection.cursor()
            
            presence_id = request.POST.get("presence_id")
            nouvelle_justif = request.POST.get("justification")
            utilisateur_id = request.session.get('user_id', 1)
            
            print(f"DEBUG - Modifying justification for presence_id: {presence_id}")
            print(f"DEBUG - New justification: {nouvelle_justif}")
            
            cursor.callproc("PKG_ADMIN_REPORTS.SP_MODIFIER_JUSTIFICATION", 
                          [int(presence_id), nouvelle_justif, utilisateur_id])
            
            cursor.close()
            print("DEBUG - Justification updated successfully")
            return redirect('absences')
        except Exception as e:
            print(f"ERROR updating justification: {e}")
            import traceback
            traceback.print_exc()
            return redirect('absences')
    
    return redirect('absences')




def Dadmin_operations(request):

    # الفلاتر
    f_date_debut = request.GET.get("date_debut", "")
    f_date_fin = request.GET.get("date_fin", "")
    f_type = request.GET.get("type", "")
    f_role = request.GET.get("role", "")
    
    # تحويل التواريخ
    date_debut = None
    date_fin = None
    
    if f_date_debut:
        try:
            date_debut = datetime.strptime(f_date_debut, '%Y-%m-%d').date()
        except:
            pass
    
    if f_date_fin:
        try:
            date_fin = datetime.strptime(f_date_fin, '%Y-%m-%d').date()
        except:
            pass
    
    cursor = None
    operations = []
    operation_types = []
    
    try:
        cursor = connection.cursor()
        
        # جلب أنواع العمليات من PL/SQL
        try:
            type_cursor = cursor.callfunc("PKG_ADMIN_OPERATIONS.FN_GET_OPERATION_TYPES", 
                                         cx_Oracle.CURSOR, [])
            operation_types = [row[0] for row in type_cursor.fetchall()]
        except Exception as e:
            print(f"Error loading operation types: {e}")
            # إذا فشل، استخدم قائمة افتراضية
            operation_types = [
                'AJOUT_ETUDIANT', 'MODIFICATION_ETUDIANT', 'SUPPRESSION_ETUDIANT',
                'SAISIE_PRESENCE', 'MODIF_JUSTIFICATION', 'IMPRESSION_RAPPORT',
                'LOGIN', 'LOGOUT'
            ]
        
        # جلب العمليات مع الفلترة
        try:
            ref_cursor = cursor.callfunc("PKG_ADMIN_OPERATIONS.FN_GET_FILTERED_OPERATIONS", 
                                        cx_Oracle.CURSOR,
                                        [date_debut, date_fin, f_type, f_role])
            
            rows = ref_cursor.fetchall()
            
            for r in rows:
                operations.append({
                    "type": r[0],
                    "date_heure": r[1],
                    "description": r[2],
                    "table_concernee": r[3],
                    "username": r[4] if r[4] else "Système",
                    "user_role": r[5] if r[5] else "SYSTEM",
                    "action_icon": r[6],
                    "action_color": r[7]
                })
                
        except Exception as e:
            print(f"Error loading operations: {e}")
            import traceback
            traceback.print_exc()
                
    except Exception as e:
        print(f"Critical error: {e}")
        operations = []
    finally:
        if cursor:
            cursor.close()
    
    context = {
        "ops": operations,
        "operation_types": operation_types,
        "user_roles": ["ADMIN", "SURVEILLANT", "SYSTEM"],
        "selected_date_debut": f_date_debut,
        "selected_date_fin": f_date_fin,
        "selected_type": f_type,
        "selected_role": f_role,
        "today": date.today().strftime('%Y-%m-%d'),
    }
    
    return render(request, "Dadmin/operations.html", context)