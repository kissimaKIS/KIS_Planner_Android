"""
TechPlanner - Décorateurs personnalisés
"""

from functools import wraps
from django.shortcuts import redirect
from django.contrib import messages


def gerant_required(view_func):
    """Décorateur : accès réservé aux Gérants (superuser ou groupe Gérants)."""
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        if request.user.is_superuser or request.user.groups.filter(name='Gérants').exists():
            return view_func(request, *args, **kwargs)
        messages.error(request, "⛔ Accès réservé au gérant.")
        return redirect('dashboard')
    return wrapper
