import { Outlet, Link } from 'react-router-dom';

export default function Layout() {
  return (
    <div className="flex h-screen bg-primary text-textprimary">
      <aside className="w-64 bg-secondary p-4 flex flex-col border-r border-bordercol">
        <h2 className="text-xl font-bold text-brpurple mb-8">AIVaaS</h2>
        <nav className="flex flex-col gap-2 flex-grow">
          <Link to="/" className="p-2 hover:bg-surface rounded">Dashboard</Link>
          <Link to="/calls" className="p-2 hover:bg-surface rounded">Calls</Link>
          <Link to="/leads" className="p-2 hover:bg-surface rounded">Leads</Link>
          <Link to="/agent" className="p-2 hover:bg-surface rounded">Agent</Link>
          <Link to="/prospects" className="p-2 hover:bg-surface rounded">Prospects</Link>
          <Link to="/billing" className="p-2 hover:bg-surface rounded">Billing</Link>
          <Link to="/analytics" className="p-2 hover:bg-surface rounded">Analytics</Link>
        </nav>
        <Link to="/login" className="p-2 text-brgreen mt-auto">Sign Out</Link>
      </aside>
      <main className="flex-1 overflow-auto bg-primary">
        <Outlet />
      </main>
    </div>
  );
}
