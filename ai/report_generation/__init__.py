"""RASD AI report-generation package with lazy exports.

Lazy imports prevent the runpy warning when executing the module with
`python -m report_generation.report_generator`.
"""
__all__ = ["generate_inspection_report", "ReportGenerationError"]

def __getattr__(name):
    if name in __all__:
        from .report_generator import generate_inspection_report, ReportGenerationError
        return {
            "generate_inspection_report": generate_inspection_report,
            "ReportGenerationError": ReportGenerationError,
        }[name]
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
