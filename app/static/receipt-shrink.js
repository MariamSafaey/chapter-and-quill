/* A receipt photo, made small enough to travel.
 *
 * A phone camera produces 3-6 MB per shot, and a hosted deploy has a hard cap
 * on the whole request (Vercel: 4.5 MB) that rejects the upload before the
 * server can say anything useful. So the photo is re-encoded in the browser
 * before the form is sent: same receipt, same text, a few hundred kilobytes.
 *
 * Rules: only images (a PDF is passed through untouched), only when it is
 * actually large, and if anything here fails the original file is kept. The
 * server also re-encodes, so a browser with JavaScript off still works.
 */
(() => {
  const MAX_EDGE = 1800;
  const QUALITIES = [0.85, 0.7, 0.55];
  const SHRINK_ABOVE = 1.2 * 1024 * 1024;

  const inputs = Array.from(document.querySelectorAll('input[type="file"][name="receipt"]'));
  if (!inputs.length || !window.DataTransfer || !window.HTMLCanvasElement) return;

  const kb = bytes => `${Math.max(1, Math.round(bytes / 1024))} KB`;

  const note = input => {
    let node = input.parentElement.querySelector('[data-receipt-note]');
    if (!node) {
      node = document.createElement('small');
      node.setAttribute('data-receipt-note', '');
      node.className = 'muted';
      input.parentElement.appendChild(node);
    }
    return node;
  };

  const reencode = (file, type) => new Promise(resolve => {
    const url = URL.createObjectURL(file);
    const image = new Image();
    image.onload = () => {
      URL.revokeObjectURL(url);
      try {
        const scale = Math.min(1, MAX_EDGE / Math.max(image.naturalWidth, image.naturalHeight));
        const canvas = document.createElement('canvas');
        canvas.width = Math.max(1, Math.round(image.naturalWidth * scale));
        canvas.height = Math.max(1, Math.round(image.naturalHeight * scale));
        const context = canvas.getContext('2d');
        // JPEG has no transparency; a screenshot on a white page must stay white.
        context.fillStyle = '#ffffff';
        context.fillRect(0, 0, canvas.width, canvas.height);
        context.drawImage(image, 0, 0, canvas.width, canvas.height);
        const attempt = index => {
          canvas.toBlob(blob => {
            if (!blob) return resolve(null);
            if (blob.size < file.size || index === QUALITIES.length - 1) {
              const name = (file.name || 'receipt').replace(/\.[^.]+$/, '') + '.jpg';
              resolve(new File([blob], name, { type: 'image/jpeg', lastModified: Date.now() }));
            } else {
              attempt(index + 1);
            }
          }, 'image/jpeg', QUALITIES[index]);
        };
        attempt(0);
      } catch (error) {
        resolve(null);
      }
    };
    image.onerror = () => {
      URL.revokeObjectURL(url);
      resolve(null);
    };
    image.src = url;
  });

  inputs.forEach(input => {
    input.addEventListener('change', async () => {
      const file = input.files && input.files[0];
      if (!file) return;
      const label = note(input);
      if (!file.type.startsWith('image/') || file.size <= SHRINK_ABOVE) {
        label.textContent = file.size > SHRINK_ABOVE ? `${file.name} · ${kb(file.size)}` : '';
        return;
      }
      label.textContent = 'Preparing the photo…';
      const smaller = await reencode(file);
      if (!smaller) {
        label.textContent = `${file.name} · ${kb(file.size)}`;
        return;
      }
      try {
        const transfer = new DataTransfer();
        transfer.items.add(smaller);
        input.files = transfer.files;
        label.textContent = `${smaller.name} · ${kb(smaller.size)} (prepared from ${kb(file.size)})`;
      } catch (error) {
        label.textContent = `${file.name} · ${kb(file.size)}`;
      }
    });
  });
})();
