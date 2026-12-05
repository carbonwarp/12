We cant predict all the features from day one. So carbonwarp-feature is a systemd-service with scripts which are features that run and get logged on an append only log so that rebasing to different ones wont show as it didnt happen if reverted. Its primarily for changes that has to happen locally.

It is currently in development
