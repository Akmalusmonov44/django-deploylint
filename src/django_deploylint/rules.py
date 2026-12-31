"""Plain-language context for every stable rule. No source values are included."""
from __future__ import annotations

# rule -> (category, why it matters)
RULES = {
    "DDL001": ("Configuration", "Debug error pages can reveal configuration details, stack traces and internal paths. Disable debug for public deployments; local development is different."),
    "DDL002": ("Secrets", "A signing key committed to source may be copied or exposed. Keep deployment keys outside source; a literal development-only key is still worth reviewing."),
    "DDL003": ("Configuration", "A wildcard accepts every Host header. Without trusted validation elsewhere, unexpected hostnames can affect redirects and links."),
    "DDL004": ("Configuration", "Django needs the real hostnames for a deployment with debug disabled. An empty list may reject legitimate requests."),
    "DDL005": ("HTTPS", "A Secure session cookie is sent only over HTTPS. Without it, a browser may send session data over an insecure connection."),
    "DDL006": ("HTTPS", "A Secure CSRF cookie reduces unintended exposure on plain HTTP. Review this after establishing HTTPS."),
    "DDL007": ("HTTPS", "HTTP requests can expose session data unless they are redirected to HTTPS. A trusted reverse proxy may already provide the redirect."),
    "DDL008": ("HTTPS", "HSTS tells browsers to prefer HTTPS for subsequent requests. Enable it only after confirming the domain works over HTTPS; mistakes can lock users out temporarily."),
    "DDL009": ("Configuration", "Django's SecurityMiddleware applies several headers and HTTPS protections. An upstream proxy may provide equivalent protections."),
    "DDL010": ("Configuration", "CSRF protection helps prevent unwanted browser-authenticated requests. Confirm that browser-facing endpoints have appropriate safeguards."),
    "DDL011": ("Configuration", "An unrestricted CORS policy allows more origins to read browser responses. Public APIs may intentionally allow this; credentialed access needs particular review."),
    "DDL012": ("Secrets", "A database password in source or a literal fallback can leak if code is shared. Keep deployment credentials in protected configuration."),
    "DDL013": ("Secrets", "Old signing keys may remain valid during rotation. Keep them secret and remove them after the appropriate transition."),
    "DDL014": ("Repository", "Tracked environment files can accidentally expose passwords and tokens in repository history. A filename alone does not prove that it contains a secret."),
    "DDL015": ("Repository", "A local database can contain private test or user data and should usually not be committed. Inspect it privately."),
    "DDL016": ("Secrets", "Django requires a signing key for security-sensitive operations. Provide a protected, generated key before deployment."),
    "DDL017": ("Secrets", "A fallback secret may be used accidentally when an environment variable is missing. Require a real deployment key rather than silently using a source default."),
    "DDL018": ("Configuration", "A truthy fallback can turn debugging on when an environment variable is missing. Make the intended default explicit."),
    "DDL019": ("Configuration", "In Python, a nonempty string such as 'False' is still truthy. Parse environment booleans explicitly instead of using bool() directly."),
    "DDL020": ("Application", "CSRF exemptions bypass a normal protective check. They may be appropriate for some independently authenticated endpoints; review the endpoint's threat model."),
    "DDL021": ("Application", "mark_safe skips normal HTML escaping. If untrusted text reaches it, the browser may interpret that text as active content."),
    "DDL022": ("Application", "Building SQL-like strings by interpolation can mix untrusted data with query syntax. Parameterized queries separate data from commands; this is a heuristic, not proof."),
    "DDL023": ("Application", "The template safe filter bypasses automatic escaping. Use it only for trusted or correctly sanitized HTML."),
    "DDL024": ("Repository", "A tracked key or credential-like filename deserves review. It may be a harmless public/test file; do not assume it contains a secret."),
    "DDL025": ("Repository", "Virtual environment files are generated dependencies, making repositories larger and potentially exposing local configuration. Track dependency declarations instead."),
    "DDL026": ("Docker", "Implicit or latest image tags can change without a code change, making builds hard to reproduce. Use a maintained version or digest and update deliberately."),
    "DDL027": ("Docker", "Running a container as root can magnify the impact of a compromise. The final image may inherit a non-root user; verify the effective user and runtime policy."),
    "DDL028": ("Docker", "Build arguments and image environment variables with secret-like names can expose credentials in image layers or metadata. Prefer build secret mounts or runtime secrets."),
    "DDL029": ("Docker", "Broadly copying a build context without an ignore file can include local databases, credentials or generated files. Limit the files entering the image."),
    "DDL030": ("Docker", "Privileged containers receive extensive host capabilities. Review whether the service actually needs these privileges."),
    "DDL031": ("Docker", "Access to the Docker daemon socket can give a container extensive control of the host's containers. Restrict this mount to carefully reviewed infrastructure."),
    "DDL032": ("Docker", "Host networking removes part of the usual network isolation. It may be appropriate in special deployments; confirm it is intentional."),
    "DDL033": ("Docker", "Credentials written directly into Compose configuration may be committed or exposed. Use protected runtime configuration or Compose secrets."),
    "DDL034": ("DRF", "DRF's default AllowAny permission does not require authentication or authorization. Public APIs may intentionally allow anonymous access; verify the intended global policy and per-view overrides."),
    "DDL035": ("DRF", "An explicit AllowAny or empty view permission list may expose a route to anonymous users. Public routes can be legitimate; review the actual endpoint."),
    "DDL036": ("DRF", "Serializing every model field can accidentally expose new sensitive fields when the model changes. Prefer an explicit list of public fields."),
    "DDL037": ("DRF", "An empty authentication-class list tells DRF not to authenticate through its configured mechanisms. Confirm that the API intentionally uses another trusted authentication design or is public."),
    "DDL038": ("DRF", "An explicitly empty throttle list disables DRF request throttling at that scope. Rate limiting may exist elsewhere; review abuse protection for public or sensitive APIs."),
}


def category(rule: str) -> str:
    return RULES.get(rule, ("Other", ""))[0]


def explanation(rule: str) -> str:
    return RULES.get(rule, ("Other", "Review this finding alongside your deployment requirements."))[1]
