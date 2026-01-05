"""
Middleware personnalisé pour vérifier l'authentification basée sur la session
Remplace @login_required de Django
"""
from django.shortcuts import redirect
from django.urls import reverse

class SessionAuthMiddleware:
    """
    Middleware pour vérifier que l'utilisateur est authentifié via session
    (sans utiliser Django User model)
    """
    
    def __init__(self, get_response):
        self.get_response = get_response
        
        # URLs qui ne nécessitent pas d'authentification
        # URLs qui ne nécessitent pas d'authentification
        self.public_urls = [
            '/login/',
            '/static/',
            '/media/',
        ]
    
    def __call__(self, request):
        # Vérifier si l'URL nécessite une authentification
        path = request.path
        
        # Permettre l'accès aux URLs publiques
        # Permettre l'accès aux URLs publiques
        if path == '/':
             is_public = True
        else:
             is_public = any(path.startswith(url) for url in self.public_urls)
        
        if not is_public:
            # Vérifier si l'utilisateur est authentifié via session
            is_authenticated = request.session.get('is_authenticated', False)
            role = request.session.get('role')
            
            if not is_authenticated:
                # Rediriger vers la page de connexion
                return redirect('login')
            
            # --- Protection RBAC (Role-Based Access Control) ---
            
            # 1. Protection Espace ADMIN
            if path.startswith('/Dadmin/') and role != 'ADMIN':
                # Si c'est un Surveillant, le rediriger vers son espace
                if role == 'SURVEILLANT':
                    return redirect('surveillant_dashboard')
                return redirect('login')
                
            # 2. Protection Espace SURVEILLANT
            if path.startswith('/surveillant/') and role != 'SURVEILLANT':
                # Si c'est un Admin, le rediriger vers son espace
                if role == 'ADMIN':
                    return redirect('admin_dashboard')
                return redirect('login')
        
        response = self.get_response(request)
        return response
