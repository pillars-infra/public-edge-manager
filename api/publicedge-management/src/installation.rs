use super::*;

fn denied() -> Error {
    error(StatusCode::FORBIDDEN, "installation_denied")
}

fn validate(grant: &Value, parameters: &Value, t: &Value) -> Result<String> {
    let subject = grant["subject"].as_array().ok_or_else(denied)?;
    if subject.len() != 3
        || subject.iter().any(|v| v.as_str().unwrap_or("").is_empty())
        || grant["action"] != "service.register"
        || grant["targetUID"].as_str().unwrap_or("").is_empty()
        || grant["targetUID"] != t["uid"]
        || &grant["parameters"] != parameters
    {
        return Err(denied());
    }
    Ok(format!("installation-{}", digest(grant)))
}

async fn decision(h: &HeaderMap) -> Result<Value> {
    let endpoint = std::env::var("PUBLICEDGE_INSTALLATION_DECISION_URL").map_err(|_| denied())?;
    let url = reqwest::Url::parse(&endpoint).map_err(|_| denied())?;
    if url.scheme() != "https" || url.path() != "/internal/v1/installation/decision" {
        return Err(denied());
    }
    let auth = h.get(header::AUTHORIZATION).ok_or_else(denied)?;
    let mut r = reqwest::Client::builder()
        .redirect(reqwest::redirect::Policy::none())
        .no_proxy()
        .timeout(std::time::Duration::from_secs(6))
        .build()
        .map_err(|_| denied())?
        .post(url)
        .header(header::AUTHORIZATION, auth.clone())
        .send()
        .await
        .map_err(|_| denied())?;
    if r.status() != StatusCode::OK {
        return Err(denied());
    }
    let mut data = Vec::new();
    while let Some(chunk) = r.chunk().await.map_err(|_| denied())? {
        if data.len() + chunk.len() > 8192 {
            return Err(denied());
        }
        data.extend_from_slice(&chunk);
    }
    serde_json::from_slice(&data).map_err(|_| denied())
}

// The approved intent is immutable. Never expose the full plan to a workload.
pub(super) async fn register(
    State(a): State<App>,
    h: HeaderMap,
    payload: std::result::Result<Json<Value>, axum::extract::rejection::JsonRejection>,
) -> Result<Response> {
    h.get(header::AUTHORIZATION)
        .and_then(|v| v.to_str().ok())
        .and_then(|s| s.strip_prefix("Bearer "))
        .filter(|s| !s.is_empty() && s.len() <= 8192)
        .ok_or(error(StatusCode::UNAUTHORIZED, "unauthorized"))?;
    let Json(parameters) = payload.map_err(|_| error(StatusCode::BAD_REQUEST, "invalid_json"))?;
    let grant = decision(&h).await?;
    let cm = a.read().await?;
    let t = target(&cm)?;
    let who = validate(&grant, &parameters, &t)?;
    let name = domain(parameters["domain"].as_str().ok_or_else(denied)?).map_err(|_| denied())?;
    let before = runtime(&cm)?;
    if let Some(existing) = before["services"].get(&name) {
        if existing != &parameters["definition"] {
            return Err(error(StatusCode::CONFLICT, "service_already_bound"));
        }
        return Ok(Json(json!({"status":"unchanged","domain":name})).into_response());
    }
    let body = json!({"action":"service.register","target":t,"parameters":parameters});
    let Json(preview) = plan_as(&a, who.clone(), body).await?;
    if decision(&h).await? != grant {
        return Err(denied());
    }
    let mut headers = HeaderMap::new();
    let key = hash(format!("{}:{}", who, preview["planID"]).as_bytes());
    headers.insert("idempotency-key", key.parse().map_err(|_| denied())?);
    let etag = preview["etag"].as_str().ok_or_else(denied)?;
    headers.insert(header::IF_MATCH, etag.parse().map_err(|_| denied())?);
    let apply = json!({"planID":preview["planID"],"planDigest":preview["planDigest"]});
    operate_as(&a, who, headers, apply).await
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn registration_is_bound_to_one_target_and_definition() {
        let t = json!({"uid":"runtime"});
        let p = json!({"domain":"example.org","definition":{"probePath":"/readyz"}});
        let g = json!({"subject":["org","instance","uid"],"action":"service.register",
            "targetUID":"runtime","parameters":p});
        assert!(validate(&g, &p, &t).is_ok());
        assert!(validate(&g, &p, &json!({"uid":"other"})).is_err());
        let mut other = p.clone();
        other["definition"]["probePath"] = json!("/admin");
        assert!(validate(&g, &other, &t).is_err());
        assert!(validate(&Value::Null, &p, &t).is_err());
    }
}
