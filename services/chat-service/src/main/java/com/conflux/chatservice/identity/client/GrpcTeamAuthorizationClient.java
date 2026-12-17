package com.conflux.chatservice.identity.client;

import com.conflux.identityservice.grpc.team.v1.GetTeamMembershipRequest;
import com.conflux.identityservice.grpc.team.v1.TeamAuthorizationGrpc;
import com.conflux.identityservice.grpc.team.v1.TeamMembershipResponse;
import com.conflux.chatservice.identity.exception.IdentityServiceUnavailableException;
import io.grpc.StatusRuntimeException;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;

import java.time.Duration;
import java.util.UUID;
import java.util.concurrent.TimeUnit;

@Component
public class GrpcTeamAuthorizationClient implements TeamAuthorizationClient {

    private final TeamAuthorizationGrpc.TeamAuthorizationBlockingStub stub;
    private final Duration deadline;

    public GrpcTeamAuthorizationClient(
            TeamAuthorizationGrpc.TeamAuthorizationBlockingStub stub,
            @Value("${app.identity.grpc-deadline}") Duration deadline) {
        if (deadline.isZero() || deadline.isNegative()) {
            throw new IllegalArgumentException("Identity gRPC deadline must be positive");
        }
        this.stub = stub;
        this.deadline = deadline;
    }

    @Override
    public boolean isMember(UUID userId, UUID teamId) {
        try {
            TeamMembershipResponse response = stub
                    .withDeadlineAfter(deadline.toMillis(), TimeUnit.MILLISECONDS)
                    .getMembership(GetTeamMembershipRequest.newBuilder()
                            .setUserId(userId.toString())
                            .setTeamId(teamId.toString())
                            .build());
            return response.getIsMember();
        } catch (StatusRuntimeException failure) {
            throw new IdentityServiceUnavailableException();
        }
    }
}
