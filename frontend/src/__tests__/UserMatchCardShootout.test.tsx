import { screen } from '@testing-library/react'
import { renderWithProviders } from './testUtils'
import UserMatchCard from '../components/UserMatchCard'

vi.mock('../services/apiClient', () => ({
    default: { get: vi.fn(), post: vi.fn(), put: vi.fn(), delete: vi.fn() },
}))

const userMatch = { id: 1, userId: 1, userName: 'Danko', matchId: 5, seasonId: 2 }

function renderCard(isShootout: boolean) {
    renderWithProviders(
        <UserMatchCard
            userMatch={userMatch}
            points={[]}
            goals={[]}
            penalties={[]}
            roster={[]}
            pointReasons={[]}
            allUserMatches={[userMatch]}
            isAuth
            isShootout={isShootout}
            onChanged={() => {}}
        />,
    )
}

describe('UserMatchCard action buttons', () => {
    test('outside the shootout it hides SO and shows the other actions', () => {
        renderCard(false)
        expect(screen.queryByRole('button', { name: 'SO' })).toBeNull()
        for (const name of ['Goal', 'PP', 'SH', 'Penalty', 'Fight won', 'Fight lost']) {
            expect(screen.getByRole('button', { name })).toBeInTheDocument()
        }
    })

    test('in the shootout it shows only SO', () => {
        renderCard(true)
        expect(screen.getByRole('button', { name: 'SO' })).toBeInTheDocument()
        for (const name of ['Goal', 'PP', 'SH', 'Penalty', 'Fight won', 'Fight lost']) {
            expect(screen.queryByRole('button', { name })).toBeNull()
        }
    })
})

describe('UserMatchCard player colour', () => {
    function renderWithColor(color: string | null | undefined) {
        renderWithProviders(
            <UserMatchCard
                userMatch={userMatch}
                points={[]}
                goals={[]}
                penalties={[]}
                roster={[]}
                pointReasons={[]}
                allUserMatches={[userMatch]}
                isAuth
                color={color}
                onChanged={() => {}}
            />,
        )
    }

    test('shows the player ring colour next to the name', () => {
        renderWithColor('red')
        const dot = screen.getByRole('img', { name: 'red' })
        expect(dot).toHaveStyle({ backgroundColor: '#e5484d' })
    })

    test('shows a hollow dot when the player has no colour', () => {
        renderWithColor(null)
        expect(screen.getByRole('img', { name: 'no colour' })).toBeInTheDocument()
    })

    test('without colours it shows no colour dot', () => {
        renderWithColor(undefined)
        expect(screen.queryByRole('img', { name: /red|no colour/ })).toBeNull()
    })
})
