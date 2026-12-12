/* CONFIG: the only place to change backend routes. Local now; set apiBase to the hosted URL when deploying. */
const GG_CONFIG={
 apiBase:"http://127.0.0.1:8000", /* hosted example: "https://api.yourteam.com" ; use "" when FastAPI serves this UI itself */
 apiPath:"/api/v1"
};
