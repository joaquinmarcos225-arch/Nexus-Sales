import { Link } from 'react-router-dom'

const linkClass =
  'font-medium text-nx-ink underline decoration-nx-border underline-offset-2 hover:text-nx-brand'

/** Términos y privacidad en pantallas de auth (sin lógica de negocio). */
export function AuthLegalFooter({ variant = 'login' }) {
  if (variant === 'register') {
    return (
      <p className="text-center text-[11px] leading-relaxed text-nx-muted">
        Al crear la cuenta aceptás las{' '}
        <Link to="/terminos" className={linkClass} target="_blank" rel="noopener noreferrer">
          condiciones del servicio
        </Link>{' '}
        y la{' '}
        <Link to="/privacidad" className={linkClass} target="_blank" rel="noopener noreferrer">
          política de privacidad
        </Link>
        .
      </p>
    )
  }

  return (
    <p className="text-center text-[11px] leading-relaxed text-nx-muted">
      <Link to="/terminos" className={linkClass} target="_blank" rel="noopener noreferrer">
        Condiciones del servicio
      </Link>
      <span className="mx-1.5 text-nx-subtle" aria-hidden>
        ·
      </span>
      <Link to="/privacidad" className={linkClass} target="_blank" rel="noopener noreferrer">
        Política de privacidad
      </Link>
    </p>
  )
}