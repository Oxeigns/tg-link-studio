import re, pathlib

def safe_name(name):
    if not re.fullmatch(r'[\w .()\-]{1,110}',name) or name.startswith('.') or name.endswith(('.', ' ')):
        raise ValueError('Use letters, digits, spaces, dots or hyphens.')
    return name

def suffix(name):
    ext=pathlib.Path(name).suffix.lower()
    return ext if re.fullmatch(r'\.[a-z0-9]{1,10}',ext) else '.bin'
