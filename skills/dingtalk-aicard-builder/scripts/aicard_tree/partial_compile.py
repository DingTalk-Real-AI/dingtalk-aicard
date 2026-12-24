"""Accept complete Tree lowering; never discard malformed authored content."""
from .core import InputError, digest


class CompileError(InputError):
    def __init__(self, stage, message, *, source_diagnostics=(), recovery_diagnostics=(), validation=None):
        super().__init__(message)
        self.stage = stage
        self.source_diagnostics = list(source_diagnostics)
        self.recovery_diagnostics = list(recovery_diagnostics)
        self.validation = validation


def compile_partial(source, strict, validate):
    try:
        messages, receipt = strict(source)
    except InputError as error:
        raise CompileError('unsupported-source', str(error)) from error
    validation = validate(messages)
    if not validation['valid']:
        raise CompileError('native-invalid', 'Native validation rejected the lowered card', validation=validation)
    diagnostics = [{'code': 'tree.single-slot-children', 'severity': 'warning',
                    'location': change['pointer'] + '/children', 'effect': 'normalized',
                    'reason': 'Preserved the nonempty single-slot children alias without discarding content'}
                   for change in receipt['changes'] if change['kind'] == 'single-slot-wrap']
    normalized = diagnostics or any(c.get('effect') == 'normalized' for c in receipt['changes'])
    receipt.update(nativeValidation=validation, outputSha256=digest(messages),
                   recoveryStatus='NORMALIZED' if normalized else 'STRICT',
                   recoveryDiagnostics=diagnostics, recoveryPolicy='complete-tree-conversion/v1')
    return messages, receipt
