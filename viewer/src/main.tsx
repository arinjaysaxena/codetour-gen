import { createRoot } from 'react-dom/client';
import { App } from './App.js';
import { BundleError, readEmbeddedBundle } from './model.js';
import './styles.css';

const root = document.getElementById('root');
if (root === null) throw new Error('Missing #root element');
const view = createRoot(root);
try {
  view.render(<App bundle={readEmbeddedBundle()} />);
} catch (error) {
  if (!(error instanceof BundleError)) throw error;
  view.render(
    <main>
      <h1>Cannot show this tour</h1>
      <p role="alert">{error.message}</p>
    </main>,
  );
}
