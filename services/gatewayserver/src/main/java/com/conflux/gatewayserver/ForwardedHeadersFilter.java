package com.conflux.gatewayserver;

import java.util.Locale;
import org.springframework.core.Ordered;
import org.springframework.core.annotation.Order;
import org.springframework.stereotype.Component;
import org.springframework.web.server.ServerWebExchange;
import org.springframework.web.server.WebFilter;
import org.springframework.web.server.WebFilterChain;
import reactor.core.publisher.Mono;

/** The public edge builds forwarding headers from the actual request, never client claims. */
@Component("sanitizeForwardedHeaders")
@Order(Ordered.HIGHEST_PRECEDENCE)
final class ForwardedHeadersFilter implements WebFilter {
    @Override
    public Mono<Void> filter(ServerWebExchange exchange, WebFilterChain chain) {
        var request = exchange.getRequest().mutate().headers(headers ->
            headers.headerNames().stream().filter(name -> name.equalsIgnoreCase("Forwarded")
                || name.toLowerCase(Locale.ROOT).startsWith("x-forwarded-")).toList().forEach(headers::remove)
        ).build();
        return chain.filter(exchange.mutate().request(request).build());
    }
}
