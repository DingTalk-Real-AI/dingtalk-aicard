"""Bounded, typed pure predicates. Unknown calls fail before rendering or effects."""
import re
from . import ContractError, read
from .fields import finite, nonblank, utf16_length, JS_WHITESPACE


def portable_pattern(pattern):
    if not isinstance(pattern, str) or not pattern or len(pattern) > 256:
        raise ContractError('Invalid regex length')
    if pattern != r'\S':
        body=pattern[1:] if pattern.startswith('^') else pattern
        # Only an unescaped final anchor is structural. Other dollar signs must
        # be escaped or inside a positive class.
        if body.endswith('$') and len(re.search(r'\\*\$$',body).group()) % 2 == 1:
            body=body[:-1]
        token=re.compile(r'(?:\[(?:\\[dw]|[A-Za-z0-9 _@:/.,$-])+\]|\\[dw\[\]{}.+*?^$\\-]|[A-Za-z0-9 _@:/,-])(?:\{[0-9]+(?:,[0-9]+)?\}|[+*?])?')
        offset=0;variable=0
        while offset<len(body):
            match=token.match(body,offset)
            if not match:
                raise ContractError('Regex is outside the bounded portable subset')
            part=match.group();quantifier=re.search(r'(\{([0-9]+)(?:,([0-9]+))?\}|[+*?])$',part)
            if quantifier:
                low,high=quantifier.group(2),quantifier.group(3)
                if low and (int(low)>4096 or high and (int(high)>4096 or int(high)<int(low))):
                    raise ContractError('Regex repetition exceeds its bound')
                variable+=int(not low or high is not None and low!=high)
            offset=match.end()
        if not body or variable>1:
            raise ContractError('Regex permits at most one variable repetition')
    try:
        re.compile(pattern, re.ASCII)
    except re.error as error:
        raise ContractError('Invalid regex') from error
    return pattern


def matches(pattern, value):
    portable_pattern(pattern)
    if pattern == r'\S':
        return nonblank(value)
    # Whitespace escapes inside complex patterns would differ across engines.
    if r'\s' in pattern or r'\S' in pattern:
        raise ContractError('Use the standalone nonblank predicate for whitespace')
    if pattern.endswith('$') and len(re.search(r'\\*\$$',pattern).group()) % 2 == 1:
        pattern=pattern[:-1]+r'\Z'
    return bool(re.search(pattern, value, re.ASCII))


def paths(value):
    if isinstance(value, dict):
        if value.get('call') == 'formatString':
            args = value.get('args')
            template = args.get('value') if isinstance(args, dict) else None
            if not isinstance(template, str):
                # A dynamically resolved template can perform a second model
                # read whose path is not statically visible to the scope gate.
                raise ContractError('Registered action formatString requires a literal template')
            for match in re.finditer(r'(\\)?\$\{([^{}]+)\}', template):
                if not match.group(1) and match.group(2).startswith('/'):
                    yield match.group(2)
        if set(value) == {'path'} and isinstance(value['path'], str):
            yield value['path']
        else:
            for child in value.values():
                yield from paths(child)
    elif isinstance(value, list):
        for child in value:
            yield from paths(child)


def typecheck(value, types, depth=0):
    if depth > 24:
        raise ContractError('Rule nesting limit exceeded')
    if type(value) is bool: return 'boolean'
    if value is None: return 'null'
    if isinstance(value, str): return 'string'
    if finite(value): return 'number'
    if not isinstance(value, dict):
        raise ContractError('Unsupported rule value')
    if set(value) == {'path'}:
        if value['path'] not in types: raise ContractError('Rule reads an unregistered path')
        return types[value['path']]
    if set(value) != {'call', 'args'} or not isinstance(value['args'], dict):
        raise ContractError('Rules require a pure call/args expression')
    name, args = value['call'], value['args']
    def exact(keys, required=None):
        if set(args) - set(keys) or not set(required if required is not None else keys) <= set(args):
            raise ContractError('Invalid arguments for ' + str(name))
    def kind(key): return typecheck(args[key], types, depth + 1)
    if name in ('and', 'or'):
        exact(['values'])
        if not isinstance(args['values'], list) or not 2 <= len(args['values']) <= 32 or any(typecheck(x, types, depth + 1) != 'boolean' for x in args['values']):
            raise ContractError('Logical operators require Boolean values')
    elif name == 'not':
        exact(['value'])
        if kind('value') != 'boolean': raise ContractError('not requires Boolean')
    elif name in ('eq', 'ne', 'gt', 'gte', 'lt', 'lte'):
        exact(['a', 'b']); left, right = kind('a'), kind('b')
        if name in ('eq', 'ne'):
            if left != right or left not in ('string', 'number', 'boolean', 'null'):
                raise ContractError('Equality requires matching scalar types')
        elif left != 'number' or right != 'number':
            raise ContractError('Ordered comparisons require numbers')
    elif name == 'cond':
        exact(['if', 'then', 'else'])
        if kind('if') != 'boolean' or kind('then') != kind('else'):
            raise ContractError('Invalid conditional types')
        return kind('then')
    elif name in ('required', 'getLength'):
        exact(['value']); typ = kind('value')
        if name == 'getLength':
            if typ != 'array': raise ContractError('getLength requires array')
            return 'number'
    elif name in ('numeric', 'length'):
        exact(['value', 'min', 'max'], ['value'])
        if kind('value') != ('number' if name == 'numeric' else 'string') or not {'min', 'max'} & set(args):
            raise ContractError('Invalid range predicate')
        for key in ('min', 'max'):
            if key in args and (not finite(args[key]) or name == 'length' and (type(args[key]) is not int or args[key] < 0)):
                raise ContractError('Range bounds must be finite literals')
        if args.get('min', float('-inf')) > args.get('max', float('inf')):
            raise ContractError('Invalid range order')
    elif name == 'regex':
        exact(['value', 'pattern'])
        if kind('value') != 'string': raise ContractError('Regex requires text')
        pattern = portable_pattern(args['pattern'])
        if pattern != r'\S' and (r'\s' in pattern or r'\S' in pattern):
            raise ContractError('Use standalone nonblank for whitespace')
    else:
        raise ContractError('Unsupported pure rule function: ' + str(name))
    return 'boolean'


def validate_checks(checks, types, read_paths=None):
    if not isinstance(checks, list) or len(checks) > 128:
        raise ContractError('Checks must be a bounded array')
    for check in checks:
        if not isinstance(check, dict) or set(check) != {'condition', 'message'} or not isinstance(check['message'], str) or not 1 <= len(check['message']) <= 500:
            raise ContractError('Each check needs a condition and nonempty message')
        if typecheck(check['condition'], types) != 'boolean':
            raise ContractError('Check conditions must return Boolean')
        if read_paths is not None and not set(paths(check['condition'])) <= set(read_paths):
            raise ContractError('Check reads outside its authorized scope')


def evaluate(value, model):
    if not isinstance(value, dict): return value
    if set(value) == {'path'}: return read(model, value['path'])
    name, args = value['call'], value['args']
    def get(key): return evaluate(args[key], model)
    if name == 'cond': return get('then') if get('if') else get('else')
    if name == 'and': return all(evaluate(v, model) for v in args['values'])
    if name == 'or': return any(evaluate(v, model) for v in args['values'])
    if name == 'not': return not get('value')
    if name == 'required':
        v = get('value'); return v is not None and not (isinstance(v, (str, list)) and len(v) == 0)
    if name == 'getLength': return len(get('value'))
    if name == 'regex': return matches(args['pattern'], get('value'))
    if name in ('numeric', 'length'):
        v = get('value'); v = utf16_length(v) if name == 'length' else v
        return args.get('min', float('-inf')) <= v <= args.get('max', float('inf'))
    if name in ('eq', 'ne', 'gt', 'gte', 'lt', 'lte'):
        a, b = get('a'), get('b')
        return {'eq': lambda: a == b, 'ne': lambda: a != b, 'gt': lambda: a > b,
                'gte': lambda: a >= b, 'lt': lambda: a < b, 'lte': lambda: a <= b}[name]()
    raise ContractError('Unsupported rule execution')


def proves_required(condition, path, kind=None):
    """Conservative structural proof, never a substring search or sample execution."""
    if not isinstance(condition, dict): return False
    if kind == 'boolean' and condition == {'path': path}:
        return True
    args = condition.get('args', {})
    if kind != 'boolean' and args.get('value') == {'path': path}:
        if condition.get('call') == 'required': return True
        if condition.get('call') == 'regex' and args.get('pattern') == r'\S': return True
        if condition.get('call') == 'length' and type(args.get('min')) is int and args['min'] > 0: return True
    return condition.get('call') == 'and' and any(proves_required(v, path, kind) for v in args.get('values', []))
