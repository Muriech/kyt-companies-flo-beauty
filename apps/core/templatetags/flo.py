from django import template

register = template.Library()


@register.filter
def kes(value):
    try:
        return f"KES {float(value):,.0f}" if float(value) == int(float(value)) else f"KES {float(value):,.2f}"
    except (TypeError, ValueError):
        return value


@register.filter
def has_perm(perms, code):
    return perms is not None and ("*" in perms or code in perms)
