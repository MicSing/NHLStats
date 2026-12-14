import { render, screen } from '@testing-library/react'
import ExpandedMatchSection from '../components/season/ExpandedMatchSection'
import type { WeeklyMatchUser } from '../types/stats'

const base: Omit<WeeklyMatchUser, 'userId' | 'userName' | 'fightsWon' | 'fightsLost'> = {
    totalPlus: 0, totalMinus: 0, totalNeutral: 0, totalGoals: 0, totalPenalties: 0,
    betResult: null, betAmount: null, betWonAmount: null, betType: null, betTargetName: null,
}

describe('ExpandedMatchSection', () => {
    test('shows each player\'s fights in the match as won–lost', () => {
        const users: WeeklyMatchUser[] = [
            { ...base, userId: 1, userName: 'Alice', fightsWon: 1, fightsLost: 2 },
            { ...base, userId: 2, userName: 'Bob', fightsWon: 0, fightsLost: 0 },
        ]
        render(<ExpandedMatchSection users={users} detail={undefined} />)

        expect(screen.getByRole('columnheader', { name: 'Fights' })).toBeInTheDocument()
        const headers = screen.getAllByRole('columnheader').map((h) => h.textContent)
        const col = headers.indexOf('Fights')
        expect(screen.getByRole('row', { name: /alice/i }).querySelectorAll('td')[col]).toHaveTextContent('1–2')
        expect(screen.getByRole('row', { name: /bob/i }).querySelectorAll('td')[col]).toHaveTextContent(/^–$/)
    })
})
