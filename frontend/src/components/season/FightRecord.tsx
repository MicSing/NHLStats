import { useTranslation } from 'react-i18next'

interface Props {
    won: number
    lost: number
}

/** A fight record as won–lost (like a fighter's W–L record); a dash when there were no fights. */
export default function FightRecord({ won, lost }: Props) {
    const { t } = useTranslation()

    if (won === 0 && lost === 0) return <span className="text-text-muted">–</span>

    return (
        <span className="font-bold tabular-nums whitespace-nowrap" title={t('season.fightsRecord', { won, lost })}>
            <span className="text-success">{won}</span>
            <span className="text-text-muted">–</span>
            <span className="text-danger">{lost}</span>
        </span>
    )
}
