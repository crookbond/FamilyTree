#!/usr/bin/env python3
import testenv  # noqa: F401  must stay first: runs this script against the TEST database
"""List all registered routes"""

import sys
sys.path.insert(0, '.')

from app import create_app

app = create_app()

print("=" * 70)
print("REGISTERED ROUTES")
print("=" * 70)

routes = []
for rule in app.url_map.iter_rules():
    routes.append((str(rule), sorted(rule.methods - {'HEAD', 'OPTIONS'})))

# Sort by path
routes.sort()

for path, methods in routes:
    methods_str = ', '.join(methods)
    print(f"{methods_str:20} {path}")

print("\n" + "=" * 70)
print(f"Total routes: {len(routes)}")
print("=" * 70)
