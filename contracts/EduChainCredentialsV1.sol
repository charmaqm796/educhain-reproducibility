// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

/// @title EduChain prototype (V1): baseline of the EduChain paper. Kept as written;
///        its weaknesses are measured by test_properties_v1.py.

contract EduChainCredentials {
    address public admin;

    struct Evaluation {
        uint8 dlScore;
        string ipfsCid;
        bytes32 evalHash;
        uint256 timestamp;
        bool isVerified;
    }

    struct Credential {
        address student;
        string courseId;
        bytes32 evalHash;
        uint256 issuedAt;
        bool isValid;
    }

    mapping(address => bool) public authorizedAIEngines;
    mapping(address => mapping(string => Evaluation)) public evaluations;
    mapping(bytes32 => Credential) public credentials;

    event EvaluationRecorded(address indexed student, string courseId, bytes32 evalHash);
    event CredentialIssued(address indexed student, string courseId, bytes32 credHash);

    modifier onlyAdmin() {
        require(msg.sender == admin, "Only admin allowed");
        _;
    }

    modifier onlyAIEngine() {
        require(authorizedAIEngines[msg.sender], "Unauthorized AI engine");
        _;
    }

    constructor() {
        admin = msg.sender;
    }

    function authorizeAIEngine(address _engine) external onlyAdmin {
        authorizedAIEngines[_engine] = true;
    }

    function recordEvaluation(
        address _student,
        string memory _courseId,
        uint8 _score,
        string memory _ipfsCid,
        bytes32 _modelHash
    ) external onlyAIEngine {
        bytes32 evalHash = keccak256(
            abi.encodePacked(_student, _courseId, _score, _modelHash, _ipfsCid, block.timestamp)
        );

        evaluations[_student][_courseId] = Evaluation({
            dlScore: _score,
            ipfsCid: _ipfsCid,
            evalHash: evalHash,
            timestamp: block.timestamp,
            isVerified: false
        });

        emit EvaluationRecorded(_student, _courseId, evalHash);
    }

    function issueCredential(
        address _student,
        string memory _courseId,
        uint8 _passingThreshold
    ) external onlyAdmin returns (bytes32) {
        Evaluation storage eval = evaluations[_student][_courseId];
        require(eval.dlScore >= _passingThreshold, "Score below threshold");
        require(!eval.isVerified, "Credential already issued");

        eval.isVerified = true;
        bytes32 credHash = keccak256(
            abi.encodePacked(_student, _courseId, eval.evalHash, block.timestamp)
        );

        credentials[credHash] = Credential({
            student: _student,
            courseId: _courseId,
            evalHash: eval.evalHash,
            issuedAt: block.timestamp,
            isValid: true
        });

        emit CredentialIssued(_student, _courseId, credHash);
        return credHash;
    }

    function verifyCredential(bytes32 _credHash) external view returns (bool, address, string memory, uint256) {
        Credential memory cred = credentials[_credHash];
        return (cred.isValid, cred.student, cred.courseId, cred.issuedAt);
    }
}
