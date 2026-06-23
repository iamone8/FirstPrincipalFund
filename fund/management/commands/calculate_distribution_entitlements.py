from django.core.management.base import BaseCommand, CommandError

from fund.models import DistributionDeclaration
from fund.services import calculate_distribution_entitlements


class Command(BaseCommand):
    help = "Calculate member distribution entitlements for a declaration reference."

    def add_arguments(self, parser):
        parser.add_argument("--reference", required=True, help="Distribution declaration reference, for example DIST-...")

    def handle(self, *args, **options):
        declaration = DistributionDeclaration.objects.filter(
            declaration_reference=options["reference"],
        ).select_related("fund", "currency", "monthly_valuation").first()
        if declaration is None:
            raise CommandError(f"Distribution declaration {options['reference']} was not found.")
        result = calculate_distribution_entitlements(declaration)
        self.stdout.write(self.style.SUCCESS(f"Calculated {len(result['entitlements'])} entitlement(s) for {declaration.declaration_reference}."))
        for warning in result["warnings"]:
            self.stdout.write(self.style.WARNING(warning))
