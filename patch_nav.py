import os

with open('ui/components/navigation.py', 'r', encoding='utf-8') as f:
    text = f.read()

lines = text.split('\n')
for i, l in enumerate(lines):
    if 'router' in l and ':' in l:
        lines[i] = l + ',\n    "📁 Personal Documents": "personal"'
        break

with open('ui/components/navigation.py', 'w', encoding='utf-8') as f:
    f.write('\n'.join(lines))
