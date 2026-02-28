import { navigate } from "vike/client/router";
import { useEffect } from "react";

/**
 * Index page — redirects to /chat.
 * In a multi-page setup you could render a landing page here.
 */
export default function IndexPage() {
  useEffect(() => {
    navigate("/chat");
  }, []);

  return null;
}
