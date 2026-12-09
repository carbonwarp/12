<div align=center>
 <img src="../../assets/luna/luna.svg" width=200/>
</div>
# Luna

Luna provides a unified way to access LLMs. , it can also run any web pages as apps. On Linux, the right Super key is often underused, so Luna brings a purpose as a convenient shortcut for opening AI Chatbots or any app.

Security :
- The surface is limited to WebKit2 so, nothing can be exploited using eval, subprocess, or pickle
- The offline view HTML-escapes everything it renders. Snapshots are read in an isolated JS world, and login-looking URLs are skipped.
- Unless opt-in, each page runs on its own isolated instance
- The permission flow fails closed on a corrupt file. 
- Screen sharing is always asked with Per-site _Block_.

> This app is intended to fill gaps in the Carbonwarp ecosystem where Linux or existing tools do not provide a suitable solution. Security is treated as a core priority.

**LLM Usage** : AI is used to assist with refactoring. Refactoring checks are carried. 
