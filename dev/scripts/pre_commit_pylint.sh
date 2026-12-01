#!/bin/bash
# Run pylint on all staged Python files
FILES=$(git diff --cached --name-only --diff-filter=ACM | grep '\.py$')
if [ -z "$FILES" ]; then
    exit 0
fi

# Run pylint and get score
SCORE=$(pylint $FILES | tail -n 1 | grep -oP '\d+\.\d+/\d+\.\d+' | cut -d'/' -f1)

THRESHOLD=8.0
# Compare score
echo "Pylint score: $SCORE"
RESULT=$(echo "$SCORE < $THRESHOLD" | bc)
if [ "$RESULT" -eq 1 ]; then
    echo "Commit blocked: Pylint score is below $THRESHOLD"
    exit 1
fi

exit 0
