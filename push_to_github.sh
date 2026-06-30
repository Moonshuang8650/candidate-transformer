#!/bin/bash
# Run this once from inside the candidate_transformer_py/ folder.
# Requires: git, gh (GitHub CLI — https://cli.github.com)
#
# Usage:
#   cd path/to/candidate_transformer_py
#   bash push_to_github.sh

set -e

REPO_NAME="candidate-transformer"

echo "→ Initializing git..."
git init
git add .
git commit -m "Initial implementation: multi-source candidate data transformer"

echo "→ Creating public GitHub repo and pushing..."
gh repo create "$REPO_NAME" --public --source=. --remote=origin --push

echo ""
echo "✓ Done! Your repo is live at:"
gh repo view --json url -q .url
