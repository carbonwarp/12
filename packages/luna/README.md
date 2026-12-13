<div align=center>
 <img src="data/luna.svg" width=200/>
</div>

# Luna

Luna provides a unified way to access LLMs. , it can also run any web pages as apps. On Linux, the right Super key is often underused, so Luna brings a purpose as a convenient shortcut for opening AI Chatbots or any app.

<table>
  <tr>
    <td><img src="https://iso.carbonwarp.com/media/luna/1.png" alt="Luna screenshot 1" width="100%"></td>
    <td><img src="https://iso.carbonwarp.com/media/luna/2.png" alt="Luna screenshot 2" width="100%"></td>
  </tr>
  <tr>
    <td><img src="https://iso.carbonwarp.com/media/luna/3.png" alt="Luna screenshot 3" width="100%"></td>
    <td><img src="https://iso.carbonwarp.com/media/luna/4.png" alt="Luna screenshot 4" width="100%"></td>
  </tr>
</table>



Security :
- The surface is limited to WebKit2 so, nothing can be exploited using eval, subprocess, or pickle
- The offline view HTML-escapes everything it renders. Snapshots are read in an isolated JS world, and login-looking URLs are skipped.
- Unless opt-in, each page runs on its own isolated instance
- The permission flow fails closed on a corrupt file. 
- Screen sharing is always asked with Per-site _Block_.

> This app is intended to fill gaps in the Carbonwarp ecosystem. Security is treated as a core priority.

**LLM Usage** : AI is used to assist with refactoring. Refactoring checks are carried. 
