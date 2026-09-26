import sys

with open('api/schemas.py', 'r') as f:
    text = f.read()

text = text.replace('token_type: str = " bearer\n', 'token_type: str = "bearer"\n')
text = text.replace('token_type: str = " bearer', 'token_type: str = "bearer"')

with open('api/schemas.py', 'w') as f:
    f.write(text)
