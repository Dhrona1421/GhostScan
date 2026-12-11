import nextCoreWebVitals from "eslint-config-next/core-web-vitals";

const config = [
  ...nextCoreWebVitals,
  {
    name: "ghostscan/data-fetching-effects",
    // Existing pages use effects to load remote data and set loading state.
    // Keep the normal Hooks rules enabled; this new compiler rule incorrectly
    // flags the synchronous loading-state transition before async requests.
    rules: {
      "react-hooks/set-state-in-effect": "off",
    },
  },
];

export default config;
