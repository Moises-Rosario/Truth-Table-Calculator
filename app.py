from flask import Flask, render_template, request, jsonify
import itertools
import re

app = Flask(__name__)

# ---- Logical helper functions ----
def implication(a, b):
    return (not a) or b

def biconditional(a, b):
    return a == b

# ---- Utilities ----
VAR_RE = re.compile(r'\b([A-Z])\b')

def extract_variables(normalized_expr):
    return sorted(set(VAR_RE.findall(normalized_expr)))

def normalize_input(expr):
    """
    Normalize user's expression:
     - uppercase variables/word-operators
     - unify operator symbols
     - convert square/curly brackets to parentheses
     - remove spaces
    """
    if expr is None:
        return ""
    expr = expr.strip()
    expr_up = expr.upper()

    # Convert alternative bracket types to parentheses so parser sees only ().
    expr_up = expr_up.replace('[', '(').replace(']', ')')
    expr_up = expr_up.replace('{', '(').replace('}', ')')

    # unify implication / biconditional / negation tokens
    expr_up = expr_up.replace("<->", "↔")
    expr_up = expr_up.replace("-->", "↔")
    expr_up = expr_up.replace("↔", "↔")
    expr_up = expr_up.replace("->", "→")
    expr_up = expr_up.replace("=>", "→")
    expr_up = expr_up.replace("→", "→")
    expr_up = expr_up.replace("~", "¬")
    expr_up = expr_up.replace("!", "¬")
    expr_up = re.sub(r'\bNOT\b', '¬', expr_up)
    expr_up = re.sub(r'\bAND\b', '∧', expr_up)
    expr_up = re.sub(r'\bOR\b', '∨', expr_up)

    # remove whitespace - tokens are explicit now
    expr_up = re.sub(r'\s+', '', expr_up)

    return expr_up

def translate_to_python(normalized_expr):
    if normalized_expr == "":
        raise ValueError("Empty expression")

    # Basic parentheses balance check (only considers parentheses now)
    balance = 0
    for ch in normalized_expr:
        if ch == '(':
            balance += 1
        elif ch == ')':
            balance -= 1
        if balance < 0:
            raise ValueError("Unmatched closing parenthesis")
    if balance != 0:
        raise ValueError("Unbalanced parentheses")

    expr = normalized_expr
    expr = expr.replace('∧', ' and ')
    expr = expr.replace('∨', ' or ')

    # Handle unary negation ¬ robustly (¬A or ¬(...))
    while '¬' in expr:
        # simple form: ¬X where X is single-letter
        new_expr = re.sub(r'¬([A-Z])', r'(not \1)', expr)
        if new_expr != expr:
            expr = new_expr
            continue

        # otherwise: ¬( ... )
        match = re.search(r'¬\(', expr)
        if not match:
            # nothing matched; break to avoid infinite loop
            break
        start = match.start()
        i = start + 2  # after '¬('
        depth = 1
        while i < len(expr) and depth > 0:
            if expr[i] == '(':
                depth += 1
            elif expr[i] == ')':
                depth -= 1
            i += 1
        if depth != 0:
            raise ValueError("Unbalanced parentheses after negation")
        operand = expr[start+2:i-1]
        expr = expr[:start] + f'(not ({operand}))' + expr[i:]

    # Robust replacement for binary operators (→ and ↔).
    # This scans for operator occurrences, selects the innermost one (by parenthesis depth),
    # extracts balanced left/right operands, and replaces with func_name(left,right).
    def replace_binary_robust(op_symbol, func_name, s):
        while op_symbol in s:
            # collect operator positions and depth
            positions = []
            depth = 0
            for idx, ch in enumerate(s):
                if ch == '(':
                    depth += 1
                elif ch == ')':
                    depth -= 1
                elif ch == op_symbol:
                    positions.append((idx, depth))

            if not positions:
                break

            # choose innermost operator (max depth)
            pos, _ = max(positions, key=lambda x: x[1])

            # extract left operand by scanning left
            li = pos - 1
            if li < 0:
                raise ValueError(f"Missing left operand for operator {op_symbol}")
            if s[li] == ')':
                # locate matching '('
                depth = 0
                end = li
                while li >= 0:
                    if s[li] == ')':
                        depth += 1
                    elif s[li] == '(':
                        depth -= 1
                        if depth == 0:
                            break
                    li -= 1
                if li < 0:
                    raise ValueError("Unbalanced parentheses while parsing left operand")
                left_start = li
                left = s[left_start:end+1]
            else:
                # expect single letter
                if re.match(r'[A-Z]', s[li]):
                    left_start = li
                    left = s[li]
                else:
                    raise ValueError(f"Invalid left operand near '{s[max(0, li-4):pos+4]}'")

            # extract right operand by scanning right
            ri = pos + 1
            if ri >= len(s):
                raise ValueError(f"Missing right operand for operator {op_symbol}")
            if s[ri] == '(':
                depth = 0
                start = ri
                while ri < len(s):
                    if s[ri] == '(':
                        depth += 1
                    elif s[ri] == ')':
                        depth -= 1
                        if depth == 0:
                            break
                    ri += 1
                if depth != 0:
                    raise ValueError("Unbalanced parentheses while parsing right operand")
                right_end = ri
                right = s[start:right_end+1]
            else:
                if re.match(r'[A-Z]', s[ri]):
                    right = s[ri]
                    right_end = ri
                else:
                    raise ValueError(f"Invalid right operand near '{s[max(0,pos-4):min(len(s), pos+5)]}'")

            replacement = f'{func_name}({left}, {right})'
            s = s[:left_start] + replacement + s[right_end+1:]
        return s

    expr = replace_binary_robust('→', 'implication', expr)
    expr = replace_binary_robust('↔', 'biconditional', expr)

    expr = re.sub(r'\s+', ' ', expr).strip()
    if not expr:
        raise ValueError("Could not translate expression")
    return expr


@app.route('/')
def home():
    return render_template('index.html')


@app.route('/generate', methods=['POST'])
def generate():
    data = request.get_json(silent=True) or {}
    raw_expr = data.get('expression', '')
    descending = bool(data.get("descending", False))

    try:
        normalized = normalize_input(raw_expr)
        variables = extract_variables(normalized)

        if len(variables) == 0:
            return jsonify({"error": "No variables found. Use A, B, C, ..."}), 400
        if len(variables) > 8:
            return jsonify({"error": "Too many variables (max 8)."}), 400

        translated = translate_to_python(normalized)

        rows = []
        for combo in itertools.product([False, True], repeat=len(variables)):
            env = dict(zip(variables, combo))
            env['implication'] = implication
            env['biconditional'] = biconditional
            result = eval(translated, {'__builtins__': None}, env)

            row = {v: bool(env[v]) for v in variables}
            row['Result'] = bool(result)
            rows.append(row)

        if descending:
            rows.reverse()

        return jsonify({"variables": variables, "rows": rows})

    except Exception as e:
        return jsonify({"error": str(e)}), 400


if __name__ == '__main__':
    app.run(debug=True)
