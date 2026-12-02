// Browser-native MathML needs no web fonts, styles from a CDN, or Node runtime.
function typeset(root) {
  for (const node of root.querySelectorAll(".rf-math:not([data-rendered])")) {
    const tex = node.textContent;
    try {
      if (tex.length > 8192) throw Error("Formula too long");
      katex.render(tex, node, {output:"mathml", displayMode:node.dataset.mode==="block",
        trust:false, throwOnError:true, strict:"error", maxExpand:300, maxSize:12});
      if (node.querySelector("merror")) throw Error("Unsupported formula");
    } catch (error) {
      node.textContent=tex; node.classList.add("math-error"); node.title=error.message;
    }
    node.dataset.rendered="true";
  }
}
