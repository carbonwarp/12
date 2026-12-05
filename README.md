
 <div align="center">
  <img src="https://carbonwarp.com/favicon.svg" alt="CW Software logo" width="200" />

  # Carbonwarp 12

  An Operating System. Atomic. Just as Reliable and Secure. 


  **[Get .iso]()**
</div>

**Carbonwarp 12 is an rpm based atomic desktop operating system for everyone, from first boot to production.**

It comes with a thoughtfully designed interface that’s clean, compact and easy to move around. 
Everything is where you’d expect it, so you can focus on your work, not on the system 

It comes with a
a file manager that’s as simple as it is capable - It Converts files and folders between more than 200 formats, right where you manage them and 
a software store with apps tailored for Carbonwarp, alongside essential applications designed to work together seamlessly by default.

>[!Note]
> **Updates that never break things** : Updates are applied atomically. They either complete fully or not at all, so the system stays far from breakage.<br/>
> **Security just as solid** : The system is locked down to the intersection point of maximum security and reliability using.


- A modified Gnome Desktop Environment.
- Uses bootc technology with Fedora Linux as the upstream.
- Comes with sudo-rs, a memory-safe Rust implementation of sudo, with plans for gradual replacement of  Core C Toolchain.
- SELinux, locked using kernel arguments and boot-time parameters.
- Restricted roles using SELinux, All users, including root, are confined to sysadm and staff.

## Roadmap

1.  Port snapd and nix (sandboxed) to work natively via kernel bind mounts.
2.  Unify the whole system themes (inspiration's from Colloid)

## Contributing

Contributions are greatly welcome. From doing version bumps (because everything's pinned to a version for stability) and markdown improvements to code contributions.
Carbonwarp 12 is licensed under GPL-v3 and contributions are accepted under its terms. This repo holds Carbonwarp 12 and its adjacent components mostly as packages, commonly .rpm along with .deb, and .pkg.tar.zst wherever possible, but all of the packages are mostly tested against Gnome and Systemd. This repo could be considered a self contained mono repo as in this agentic era, AI assistance is quiet better at monorepos than traditional ones and it does not mean this project accepts ai generated slops and therefore, all codes should be well-tested. [Learn More](CONTRIBUTING.md).

### License and Credits

Carbonwarp 12 is Licensed under GPL-v3 only and utilizes third party components that are subject to their own licensing. They include, but not limited to, Fedora, CentOS, Gnome, uBlue, Bluebuild, [etc](credits.md).
 
