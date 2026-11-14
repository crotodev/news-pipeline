import { Link } from "react-router-dom";
export function IncidentLink({ context }: { context: string }) {
  return (
    <p>
      <Link to="/alerts">Investigate {context} incidents ↗</Link>
      <span className="ops-intro">
        {" "}
        · shared authenticated incident register; select a condition to inspect
        its affected stages and exact window.
      </span>
    </p>
  );
}
