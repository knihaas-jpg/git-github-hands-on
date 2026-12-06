const IMAGE_CASES = ["missing", "empty", "generic", "filename", "descriptive", "decorative"];
const LINK_CASES = ["empty", "generic", "raw-url", "duplicate-label", "descriptive"];
const HEADING_CASES = ["skipped", "empty", "ordered"];

function imageMarkup(kind, id) {
  switch (kind) {
    case "missing":
      return `<img src="/images/${id}.jpg">`;
    case "empty":
      return `<img src="/images/${id}.jpg" alt="">`;
    case "generic":
      return `<img src="/images/${id}.jpg" alt="Photo of a person">`;
    case "filename":
      return `<img src="/images/${id}.jpg" alt="${id}.jpg">`;
    case "decorative":
      return `<img src="/images/${id}.svg" role="presentation">`;
    default:
      return `<img src="/images/${id}.jpg" alt="A teacher helping a student read">`;
  }
}

function linkMarkup(kind, id) {
  switch (kind) {
    case "empty":
      return `<a href="/pages/${id}"></a>`;
    case "generic":
      return `<a href="/pages/${id}">Click here</a>`;
    case "raw-url":
      return `<a href="https://example.test/${id}">https://example.test/${id}</a>`;
    case "duplicate-label":
      return `<a href="/first/${id}">Learn more</a> <a href="/second/${id}">Learn more</a>`;
    default:
      return `<a href="/pages/${id}">Read the application guide</a>`;
  }
}

function headingMarkup(kind, id) {
  if (kind === "skipped") return `<h1>${id} information</h1><h3>Next section</h3>`;
  if (kind === "empty") return `<h1>${id} information</h1><h2></h2>`;
  return `<h1>${id} information</h1><h2>Next section</h2>`;
}

module.exports = Array.from({ length: 30 }, (_, index) => {
  const id = `fixture-${String(index + 1).padStart(2, "0")}`;
  const image = IMAGE_CASES[index % IMAGE_CASES.length];
  const link = LINK_CASES[Math.floor(index / 2) % LINK_CASES.length];
  const heading = HEADING_CASES[Math.floor(index / 3) % HEADING_CASES.length];
  return {
    id,
    image,
    link,
    heading,
    html: `<!doctype html><html lang="en"><head><meta charset="utf-8"><title>${id}</title></head>
      <body><main>${headingMarkup(heading, id)}<p>Information for editors and visitors.</p>
      ${imageMarkup(image, id)}<p>${linkMarkup(link, id)}</p></main></body></html>`,
  };
});
