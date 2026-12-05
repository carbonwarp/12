#define PAM_SM_ACCOUNT
#include <syslog.h>
#include <security/pam_modules.h>
#include <security/pam_ext.h>
#include <selinux/selinux.h>

int pam_sm_acct_mgmt(pam_handle_t *pamh, int flags, int argc, const char **argv) {
    (void)flags; (void)argc; (void)argv;

    if (is_selinux_enabled() != 1) {
        pam_syslog(pamh, LOG_CRIT, "SELinux disabled - login blocked");
        return PAM_PERM_DENIED;
    }
    if (security_getenforce() != 1) {
        pam_syslog(pamh, LOG_CRIT, "SELinux not enforcing - login blocked");
        return PAM_PERM_DENIED;
    }
    if (security_get_boolean_active("secure_mode_policyload") != 1) {
        pam_syslog(pamh, LOG_CRIT, "policy lock not active - login blocked");
        return PAM_PERM_DENIED;
    }
    return PAM_SUCCESS;
}
