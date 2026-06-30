from accounts.models import UserPreference

from .local_access_windows import portal_availability_banner_for_user
from .models import Fund
from .ui import build_sidebar_sections


def current_fund(request):
    context = {"current_fund": Fund.objects.select_related("base_currency").first()}
    user = getattr(request, "user", None)
    if getattr(user, "is_authenticated", False):
        preference, _ = UserPreference.objects.get_or_create(user=user)
        context.update(
            {
                "ui_theme": preference.theme,
                "ui_compact_density": preference.compact_density,
                "sidebar_sections": build_sidebar_sections(user, current_path=request.path),
                "portal_availability_banner": portal_availability_banner_for_user(user),
            }
        )
    else:
        context.update({"ui_theme": UserPreference.Theme.SYSTEM, "ui_compact_density": False, "sidebar_sections": []})
    return context
