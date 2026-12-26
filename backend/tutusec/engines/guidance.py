"""Plain-language background per weakness class.

Used only to complete a finding a scanner already reported. It is general guidance about the class of issue,
and is labelled that way in the UI and the report.
"""
KB: dict[str, tuple[str, str]] = {
    "CWE-22": ("An attacker may read or overwrite files outside the intended folder.", "Exposure of configuration, credentials or customer files."),
    "CWE-77": ("An attacker may run their own commands on your server.", "Full loss of control of the server and the data on it."),
    "CWE-78": ("An attacker may run their own commands on your server.", "Full loss of control of the server and the data on it."),
    "CWE-79": ("An attacker may run script in another user's browser and act as that user.", "Account takeover, data theft from users and loss of trust."),
    "CWE-89": ("An attacker may read, change or delete database records.", "Customer data breach, with possible notification duties under laws such as GDPR or the NDPA."),
    "CWE-94": ("An attacker may run their own code inside your application.", "Full loss of control of the application and its data."),
    "CWE-95": ("An attacker may run their own code inside your application.", "Full loss of control of the application and its data."),
    "CWE-200": ("Internal details help an attacker plan further steps.", "Raises the likelihood that another weakness is exploited."),
    "CWE-250": ("A compromised process has more power than it needs.", "A small breach becomes a larger and costlier one."),
    "CWE-284": ("People may reach data or actions that are not meant for them.", "Exposure or loss of customer data."),
    "CWE-295": ("Someone on the network may impersonate the server and read traffic.", "Interception of credentials and personal data."),
    "CWE-306": ("A sensitive action may be available without signing in.", "Unauthorised changes or data access."),
    "CWE-311": ("Data may be readable while stored or in transit.", "Exposure of credentials and personal data."),
    "CWE-319": ("Traffic may be read or changed on the network.", "Interception of credentials and personal data."),
    "CWE-321": ("Anyone with the code can use the key.", "Unauthorised use of accounts and services at your cost."),
    "CWE-326": ("Protected data may be recovered with modest effort.", "Exposure of data believed to be protected."),
    "CWE-327": ("Protected data may be recovered or forged.", "Exposure of data believed to be protected."),
    "CWE-328": ("Password hashes may be reversed quickly after a leak.", "User account compromise, including on other sites."),
    "CWE-330": ("Tokens or codes may be guessed.", "Account takeover."),
    "CWE-338": ("Tokens or codes may be guessed.", "Account takeover."),
    "CWE-346": ("Other websites may be able to read responses meant for your users.", "Exposure of user data through a malicious site."),
    "CWE-347": ("Forged tokens may be accepted as genuine.", "Account takeover, including administrator accounts."),
    "CWE-352": ("Another website may trigger actions as a signed-in user.", "Unauthorised transactions or account changes."),
    "CWE-489": ("Debug features may reveal internals or allow code execution.", "Exposure of data and server compromise."),
    "CWE-502": ("Crafted data may run code when it is loaded.", "Full loss of control of the application and its data."),
    "CWE-601": ("Users may be sent from your site to a malicious one.", "Phishing that borrows your brand."),
    "CWE-611": ("Crafted XML may read local files or reach internal systems.", "Exposure of configuration and internal data."),
    "CWE-614": ("Session cookies may be exposed on unencrypted connections.", "Account takeover."),
    "CWE-693": ("A browser safeguard that limits other attacks is absent.", "Other weaknesses become easier to exploit."),
    "CWE-732": ("Data may be readable or writable by people who should not have access.", "Exposure or loss of customer data."),
    "CWE-798": ("Anyone who can see the code can use the credential.", "Unauthorised use of accounts and services at your cost, or a data breach."),
    "CWE-918": ("Your server may be used to reach internal systems.", "Exposure of cloud credentials and internal services."),
    "CWE-942": ("Other websites may be able to read responses meant for your users.", "Exposure of user data through a malicious site."),
    "CWE-1021": ("Your pages may be embedded in a malicious site to trick users into clicking.", "Unintended actions by customers."),
    "CWE-1104": ("Attackers often target known flaws in outdated packages because details are public.", "Breach through a problem that already has a published fix."),
}
DEFAULT = ("The effect depends on how this code or component is used.", "Review in context to judge the effect on your users and operations.")


def background(cwe: str) -> tuple[str, str]:
    return KB.get(cwe, DEFAULT)
