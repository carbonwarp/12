<div align=center>
	<img src="../assets/seza/seza_wordmark.svg" width=200 />
</div>

# SEZA
## Security Enhanced Z Architecture
---

> [!INFO] TL:DR;
> Before user authenticates for login, SEZA ensures that SELinux is enabled and enforcing. After authentication, SELinux helps protect the SEZA component from tampering, such as unauthorized replacement or shadowing; policy violations can be denied and logged.

SEZA locks _SELinux_ in its enforcing mode, enables the _secure_mode_policyload_ at boot (via a systemd service), and sets it to enforcing (if it is not) which locks the enforcement state and prevents policy or mode changes without a reboot (and after reboot, access will be denied via _seza_pam_ if the _LSM_'s found to be permissive / disabled).

> [!IMPORTANT] IMPORTANT
> Carbonwarp OS built to revolve around SEZA in security contexts and SEZA to Carbonwarp in compatibility so, Carbonwarp has suitable base  SEZA requires which it can't enforce by itself as a package (Lockdown Integrity & Confidentiality, SELinux LSM, Systemd, Immutable Standard Bootc Root , etc)

The systemd-service loads the script after local-fs.target and before systemd-user-sessions.service. It won't fail trying to do something whose files are not mounted yet while making sure it reasonably runs before PAM (Since _pam_seza.so_ checks for SELinux's enforcing state).

 Service `seza-grub` changes _grub_ password (with a random 128 char string atomically) each time the system boots that effectively disables editing _grub_. _pam_seza_ hooks with _system-auth_, _password-auth_ via _authselect_ and removes its shadow from _etc_ at every boot. 

<div align=center>
	<img src="../assets/seza/seza.svg" width=200 /><br/>
	<img src="../assets/seza/seza_actual.svg" width=200 />	
</div>
