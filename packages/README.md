# Carbonwarp Packages

Carbonwarp’s modular architecture is reflected in how it’s built. Anything that can be packaged independently is built as a standalone package and added to the base. Whever it's worth the effort packages for other distributions are carried out too (ie. flatpak or native .rpm, .deb, and pkg.tar.zst)

Builds are managed with Justfiles. The default recipe builds the packages and places the artifacts in _dist_, which is then published. Builds are triggered only by tags in the format _{PACKAGE_NAME}-v{VERSION}_.

This monorepo previously kept packages, build files, and Justfiles as siblings directly under the repository root. It has since been refactored and is gradually moving toward a vendored namespace at _/usr/share/carbonwarp/{PACKAGE}_.

Feel free to embrace this open-source project and contribute under the GPLv3 license.

| Package                | Description                                             | Status                     |
| ---------------------- | ------------------------------------------------------- | -------------------------- |
| browsing-exp           | Browser UI                                              | Published                  |
| carbonwarp-backgrounds | Carbonwarp 12 Wallpapers                                | Published                  |
| carbonwarp-feature     | -                                                       | WIP                        |
| carbonwarp-logos       | Carbonwarp 12 Logos                                     | Published                  |
| cboot                  | Unify Carbonwarp SDLC                                   | Backlog                    |
| clearui                | Carbonwarp 12 UI                                        | Published                  |
| cpm                    | Universal Linux Package Manager                         | Moved to a standalone repo |
| filinux                | Repackage of upstream filee                             | Published                  |
| luna                   | LLM Interface                                           | Published                  |
| seza                   | Security Enhanced Z Architecture for Carbonwarp Systems | WIP                        |
| software               | Software store for Carbonwarp 12                        | Published                  |








 
  

