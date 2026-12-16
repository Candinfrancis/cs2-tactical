import '@testing-library/jest-dom/vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { ErrorBoundary } from '../ErrorBoundary';

function Bomb({ explode }: { explode: boolean }) {
  if (explode) throw new Error('Crash simulado');
  return <div>Vista saudável</div>;
}

describe('ErrorBoundary', () => {
  it('renders fallback UI on child error and recovers on reset click', () => {
    const spy = vi.spyOn(console, 'error').mockImplementation(() => {});
    let shouldExplode = true;

    const { rerender } = render(
      <ErrorBoundary>
        <Bomb explode={shouldExplode} />
      </ErrorBoundary>
    );

    expect(screen.getByText('Algo correu mal nesta vista')).toBeInTheDocument();
    expect(screen.getByText('Crash simulado')).toBeInTheDocument();

    shouldExplode = false;
    rerender(
      <ErrorBoundary>
        <Bomb explode={shouldExplode} />
      </ErrorBoundary>
    );

    fireEvent.click(screen.getByRole('button', { name: 'Recarregar Vista' }));
    expect(screen.getByText('Vista saudável')).toBeInTheDocument();
    spy.mockRestore();
  });
});
